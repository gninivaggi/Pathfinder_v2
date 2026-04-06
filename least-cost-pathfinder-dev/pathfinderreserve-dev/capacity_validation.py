import json
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta, timezone
import io
from google.cloud import secretmanager


# def download_cert(bucket_name, source, destination):
#     """Download certificate from GCS bucket"""
#     storage_client = storage.Client()
#     bucket = storage_client.bucket(bucket_name)
#     blob = bucket.blob(source)
#     blob.download_to_filename(destination)
#     logger.info(f'Downloaded {source} to {destination}')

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
        self.CERT_PATH_LOCAL = f'{self.HOME}/TransToolGE_cert.pem'
        self.OASIS_UN_SECRET_PATH = 'projects/296045995294/secrets/trans_tool_username/versions/latest'
        self.OASIS_PW_SECRET_PATH = 'projects/296045995294/secrets/trans_tool_password/versions/latest'

        self.OASIS_UN_SECRET = get_secret_string(self.OASIS_UN_SECRET_PATH)
        self.OASIS_PW_SECRET = get_secret_string(self.OASIS_PW_SECRET_PATH)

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

    def oasis_request(self, provider: str, source: str, sink: str,
                      service_increment: str, start_time: str, stop_time: str, ts_class: str,
                      ts_period: str, ts_subclass: str, ts_type: str, ts_window: str, path_name: str) -> pd.DataFrame:
        """
        Query OASIS for line availability and verify capacity
        """
        try:
            # Get credentials
            oasis_un = self.OASIS_UN_SECRET
            oasis_pw = self.OASIS_PW_SECRET

            # Download certificates
            cert = self.CERT_PATH_LOCAL

            params = {
                'ver': '3.3',
                'templ': self.endpoint,
                'fmt': 'data',
                'RETURN_TZ': 'UT',
                'TIME_OF_LAST_UPDATE': self.day_start,
                'PRIMARY_PROVIDER_CODE': provider,
                'PRIMARY_PROVIDER_DUNS': self.DUNS[provider],
                'user': oasis_un,
                'passwd': oasis_pw,
                'POINT_OF_RECEIPT': source,
                'POINT_OF_DELIVERY': sink,
                'SERVICE_INCREMENT': service_increment,
                'START_TIME': start_time,
                'STOP_TIME': stop_time,
                'TS_CLASS': ts_class,
                'TS_PERIOD': ts_period,
                'TS_SUBCLASS': ts_subclass,
                'TS_TYPE': ts_type,
                'TS_WINDOW': ts_window,
                'PATH_NAME': path_name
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

            # # Parse response
            # df = pd.read_csv(io.StringIO(response.content.decode('utf-8')), skiprows=10)
            # df.columns = df.columns.str.replace('COLUMN_HEADERS=', '')

            # Print response details for debugging
            print(f"Response status: {response.status_code}")
            print(f"Response headers: {response.headers}")
            print(f"First 200 characters of response: {response.content[:200]}")
            
            # Check if response is empty
            if not response.content or len(response.content.strip()) == 0:
                raise Exception("Empty response from OASIS API")

            # Parse response
            try:
                df = pd.read_csv(io.StringIO(response.content.decode('utf-8')), skiprows=10)
                df.columns = df.columns.str.replace('COLUMN_HEADERS=', '')
                return df
            except Exception as parse_error:
                raise Exception(f"Failed to parse CSV: {str(parse_error)}, Response content: {response.content[:500]}")

            return df

        except Exception as e:
            print(f"Failed to query OASIS for {provider} {source}->{sink}: {str(e)}")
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

        # Get parameters for all lines
        start_time = json_response.get('start_time')
        stop_time = json_response.get('stop_time')
        service_increment = json_response.get('service_increment')

        # Extract the path list from the JSON response
        lines = json_response.get('lines', [])

        # Loop through each line in the path list
        for line in lines:
            # Extract parameters from the line dictionary
            provider = line.get('provider')
            # source = line.get('standardized_por')
            # sink = line.get('standardized_pod')
            source = line.get('point_of_receipt')
            sink = line.get('point_of_delivery')
            ts_class = line.get('ts_class')
            ts_period = line.get('ts_period')
            ts_subclass =  '' if line['ts_subclass'] is None or str(line['ts_subclass']).lower() == 'none' else line['ts_subclass']
            ts_type = line.get('ts_type')
            ts_window = line.get('ts_window')
            path_name = line.get('path')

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
                ts_window=ts_window,
                path_name=path_name
            )

            """
            ADD SOMETHING FOR IF THE RESULT RETURNS NOTHING OR MORE THAN 2 LINES BECAUSE
            THAT WOULD BE ABSOLUTELY FUCKED 
            """

            # Append the result to the dataframe
            if result_df.empty:
                result_df = line_df
            else:
                result_df = pd.concat([result_df, line_df], ignore_index=True)

        return result_df

    def get_effective_capacity(self, df):
        """
        Takes the result from query lines and pulls the POR, POD, and minimum capacity for each line.
        Works for any number of hours
        """
        # For this purpose, POR and POD must be unique identifiers for a line since how can a path possibly
        # go through the same POR and POD twice
        grouped = df.groupby(['POINT_OF_RECEIPT', 'POINT_OF_DELIVERY'], dropna=False)

        result = pd.DataFrame()
        for a, b in grouped:
            result = result._append(pd.DataFrame(
                {
                    'POINT_OF_RECEIPT': a[0],
                    'POINT_OF_DELIVERY': a[1],
                    'CAPACITY': b['CAPACITY'].min()
                }, index=[0]
            ))

        return result

    def check_capacity(self, json_response):
        """
        Orchestrates the entire process:
        1. Queries all the lines
        2. Gets the minimum capacity for each line over the time range
        3. Compares it to the original lines to see if each one is still valid.
        4. If all true, continue on as expected
        5. If any false, do not reserve lines and update transoffering with the incorrect lines
        """
        # Query the lines
        queried_lines = self.query_lines(json_response)

        # Find effective capacity
        capacity = self.get_effective_capacity(queried_lines)

        # Look at the original lines
        request_lines = pd.DataFrame(json_response['lines'])

        # Join and compare
        merged = pd.merge(queried_lines, capacity, how='left', on=['POINT_OF_RECEIPT', 'POINT_OF_DELIVERY'])
        merged['validity'] = merged['CAPACITY_y'] >= merged['CAPACITY_x']

        # Manage result
        if merged['validity'].all():
            return {
                'validity': True
            }
        else:
            # POR and POD of the rows that are false
            keys = merged[merged['validity'] == False][['POINT_OF_RECEIPT', 'POINT_OF_DELIVERY']]

            # Queried lines that do not have enough capacity
            false_rows = queried_lines.merge(keys, on=['POINT_OF_RECEIPT', 'POINT_OF_DELIVERY'])
            false_rows_dict = false_rows.to_dict(orient='records')

            """
            Add functionality here to update transoffering table
            """

            return {
                'validity': False,
                'incorrect_lines': false_rows_dict
            }