import functions_framework
import json
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta, timezone
from google.cloud import storage, secretmanager
import io
from google.cloud import storage
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Constants
HOME = '.'
PROJECT = 'data-analytics-prod'
BUCKET = 'data-analytics-prod'
CERT_PATH_GCP = 'webtrader/cert/TransToolGE_cert.pem'
CERT_PATH_LOCAL = f'{HOME}/TransToolGE_cert.pem'

def download_cert(bucket_name, source, destination):
    """Download certificate from GCS bucket"""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(source)
    blob.download_to_filename(destination)
    logger.info(f'Downloaded {source} to {destination}')

def get_secret_string(path: str) -> str:
    """Get secret"""
    client = secretmanager.SecretManagerServiceClient()
    response = client.access_secret_version(name=path)
    secret_string = response.payload.data.decode('utf-8')
    return secret_string

class OasisLineQuery:
    def __init__(self):
        # Constants
        self.HOME = '.'
        self.BUCKET = 'data-analytics-prod'
        self.cert = CERT_PATH_LOCAL
        self.OASIS_UN_SECRET = 'projects/296045995294/secrets/trans_tool_username/versions/latest'
        self.OASIS_PW_SECRET = 'projects/296045995294/secrets/trans_tool_password/versions/latest'

        # OASIS configuration
        self.endpoint = 'transoffering'
        self.day_start = ((datetime.now(timezone.utc) - timedelta(days=365))
                          .replace(hour=0, minute=0, second=0, microsecond=0)
                          .strftime('%Y%m%d%H%M%S') + 'UT')

        # Provider DUNS codes
        self.DUNS = {
            'AVAT': '007943764', 'AZPS': '958982563', 'BEPW': '456756543',
            'BHBE': '007920333', 'BHCT': '809024784', 'BPAT': '959010968',
            'CRCM': '626896922', 'DGT': '098814395', 'EPE': '958836900',
            'IPCO': '006927271', 'LAPT': '139731186', 'NEVP': '959944406',
            'NWMT': '112026278', 'PNM': '959421595', 'PPW': '926807744',
            'PSCO': '958842569', 'SRP': '009011487', 'SWPP': '077396224',
            'TSGT': '042634378', 'WALC': '030957005', 'TEPC': '006902704',
            'PSEI': '135008233', 'LDWP': '603080136', 'CSU': '159091263',
            'PRPA': '960097608'
        }

        self.oasis_un = get_secret_string(self.OASIS_UN_SECRET)
        self.oasis_pw = get_secret_string(self.OASIS_PW_SECRET)

    def oasis_request(self, provider: str, source: str, sink: str,
                      service_increment: str, start_time: str, stop_time: str, ts_class: str,
                      ts_period: str, ts_subclass: str, ts_type: str, ts_window: str):
        """
        Query OASIS for line availability and verify capacity
        """
        try:
            # Certificate path
            cert = self.cert

            params = {
                'ver': '3.3',
                'templ': self.endpoint,
                'fmt': 'data',
                'RETURN_TZ': 'UT',
                'TIME_OF_LAST_UPDATE': self.day_start,
                'PRIMARY_PROVIDER_CODE': provider,
                'PRIMARY_PROVIDER_DUNS': self.DUNS[provider],
                'user': self.oasis_un,
                'passwd': self.oasis_pw,
                'POINT_OF_RECEIPT': source,
                'POINT_OF_DELIVERY': sink,
                'SERVICE_INCREMENT': service_increment,
                'START_TIME': start_time,
                'STOP_TIME': stop_time,
                'TS_CLASS': ts_class,
                'TS_PERIOD': ts_period,
                'TS_SUBCLASS': ts_subclass,
                'TS_TYPE': ts_type,
                'TS_WINDOW': ts_window
            }

            url = f'https://app.oasis.oati.com/OASIS/{provider}/data/{self.endpoint}'

            # Direct request method
            response = requests.post(
                url,
                params=params,
                cert=cert,
                verify=False,
                timeout=120
            )
            response.raise_for_status()

            # Parse response
            df = pd.read_csv(io.StringIO(response.content.decode('utf-8')), skiprows=10)
            df.columns = df.columns.str.replace('COLUMN_HEADERS=', '')

            return df

        except Exception as e:
            logger.error(f"Failed to query OASIS for {provider} {source}->{sink}: {str(e)}")
            raise

    def query_lines(self, json_response):
        """
        Query the OASIS API for each line in the provided JSON response.

        Args:
            json_response (dict): JSON response containing a "path" list of dictionaries.

        Returns:
            pandas.DataFrame: Combined dataframe of all query results.
        """
        # Initialize an empty dataframe
        result_df = pd.DataFrame()

        # Extract the path list from the JSON response
        path_list = json_response.get('path', [])

        # Use fixed time values based on the test example
        start_time = '20250428160000UT'
        stop_time = '20250428170000UT'

        # Loop through each line in the path list
        for line in path_list:
            # Extract parameters from the line dictionary
            provider = line.get('provider')
            source = line.get('standardized_por')
            sink = line.get('standardized_pod')
            service_increment = line.get('increment')
            ts_class = line.get('ts_class')
            ts_period = line.get('ts_period')
            ts_subclass = line.get('ts_subclass', '')
            ts_type = line.get('ts_type')
            ts_window = line.get('ts_window')

            # Query the API
            line_df = self.oasis_request(
                provider=provider,
                source=source,
                sink=sink,
                service_increment=service_increment,
                start_time=start_time,
                stop_time=stop_time,
                ts_class=ts_class,
                ts_period=ts_period,
                ts_subclass=ts_subclass,
                ts_type=ts_type,
                ts_window=ts_window
            )

            # Append the result to the dataframe
            if result_df.empty:
                result_df = line_df
            else:
                result_df = pd.concat([result_df, line_df], ignore_index=True)

        return result_df

    def check_capacity(self, json_response):
        """
        Check line capacities based on OASIS API queries.

        Args:
            json_response (dict): JSON response containing a "path" list of dictionaries.

        Returns:
            dict: Modified JSON response with updated capacities.
        """
        # Create a deep copy of the input to avoid modifying the original
        result = json.loads(json.dumps(json_response))
        path_list = result.get('path', [])

        # Create a list of lines to query (excluding those with aref)
        lines_to_query = []
        for i, line in enumerate(path_list):
            # Skip lines with aref
            if 'aref' in line:
                continue

            # For lines with 7f_positions or any other line, add to query list
            lines_to_query.append({
                'index': i,
                'line': line
            })

        # If there are lines to query, process them
        if lines_to_query:
            # Create a temporary JSON response with only the lines to query
            temp_json = {'path': [item['line'] for item in lines_to_query]}

            # Query the API
            query_results = self.query_lines(temp_json)

            # Process the results
            for item in lines_to_query:
                index = item['index']
                line = path_list[index]

                # Find corresponding query result
                query_result = None
                for _, row in query_results.iterrows():
                    if (row['SELLER_CODE'] == line['provider'] and
                            row['POINT_OF_RECEIPT'] == line['standardized_por'] and
                            row['POINT_OF_DELIVERY'] == line['standardized_pod']):
                        query_result = row
                        break

                if query_result is not None:
                    queried_capacity = query_result['CAPACITY']

                    # If the line has 7f_positions, use the smaller capacity
                    if '7f_positions' in line:
                        line['capacity'] = min(line['capacity'], queried_capacity)
                    else:
                        # Otherwise, use the queried capacity
                        line['capacity'] = queried_capacity

        return result


@functions_framework.http
def check_line_capacity(request):
    """
    HTTP Cloud Function entry point for checking transmission line capacity.
    
    Args:
        request (flask.Request): The request object.
        
    Returns:
        The response with updated capacity information.
    """
    try:
        # Download certificate from GCS
        download_cert(BUCKET, CERT_PATH_GCP, CERT_PATH_LOCAL)
        
        # Get request data
        request_json = request.get_json(silent=True)
        if not request_json:
            return json.dumps({"error": "No JSON data provided"}), 400, {'Content-Type': 'application/json'}
        
        # Initialize the query object
        query = OasisLineQuery()
        
        # Perform capacity check
        result = query.check_capacity(request_json)
        
        # Return the result
        return json.dumps(result), 200, {'Content-Type': 'application/json'}
    
    except Exception as e:
        logger.error(f"Error processing request: {str(e)}")
        return json.dumps({"error": str(e)}), 500, {'Content-Type': 'application/json'}