# oasis_query.py

import logging
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timedelta, timezone
from google.cloud import storage, secretmanager
import io
requests.packages.urllib3.disable_warnings()

class OasisLineQuery:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Constants
        self.BUCKET = 'data-analytics-prod'
        self.GCP_CERTIFICATE_PUBLIC = 'webtrader/cert/data_analytics_webtrader_publiccert.pem'
        self.LOCAL_CERTIFICATE_PUBLIC = './data_analytics_webtrader_publiccert.pem'
        self.GCP_CERTIFICATE_PRIVATE = 'webtrader/cert/data_analytics_webtrader_privatekey.pem'
        self.LOCAL_CERTIFICATE_PRIVATE = './data_analytics_webtrader_privatekey.pem'
        self.OASIS_UN_SECRET = 'projects/296045995294/secrets/oati_oasis_username/versions/latest'
        self.OASIS_PW_SECRET = 'projects/296045995294/secrets/oati_oasis_password/versions/latest'
        
        # OASIS configuration
        self.endpoint = 'transoffering'
        self.day_start = ((datetime.now(timezone.utc) - timedelta(days=365))
                         .replace(hour=0, minute=0, second=0, microsecond=0)
                         .strftime('%Y%m%d%H%M%S') + 'UT')
        
        # Provider DUNS codes
        self.DUNS = {
            'AVAT':'007943764', 'AZPS':'958982563', 'BEPW':'456756543',
            'BHBE':'007920333', 'BHCT':'809024784', 'BPAT':'959010968',
            'CRCM':'626896922', 'DGT':'098814395', 'EPE':'958836900',
            'IPCO':'006927271', 'LAPT':'139731186', 'NEVP':'959944406',
            'NWMT':'112026278', 'PNM':'959421595', 'PPW':'926807744',
            'PSCO':'958842569', 'SRP':'009011487', 'SWPP':'077396224',
            'TSGT':'042634378', 'WALC':'030957005', 'TEPC':'006902704',
            'PSEI':'135008233', 'LDWP':'603080136', 'CSU':'159091263',
            'PRPA':'960097608'
        }

    def _get_secret_string(self, path: str) -> str:
        """Get secret from Secret Manager"""
        client = secretmanager.SecretManagerServiceClient()
        response = client.access_secret_version(name=path)
        return response.payload.data.decode('utf-8')

    def _download_certificates(self) -> None:
        """Download certificates from GCS"""
        try:
            storage_client = storage.Client()
            bucket = storage_client.bucket(self.BUCKET)
            
            # Download public cert
            public_blob = bucket.blob(self.GCP_CERTIFICATE_PUBLIC)
            public_blob.download_to_filename(self.LOCAL_CERTIFICATE_PUBLIC)
            
            # Download private cert
            private_blob = bucket.blob(self.GCP_CERTIFICATE_PRIVATE)
            private_blob.download_to_filename(self.LOCAL_CERTIFICATE_PRIVATE)
            
        except Exception as e:
            self.logger.error(f"Failed to download certificates: {str(e)}")
            raise

    def oasis_request(self, provider: str, source: str, sink: str, 
                     service_increment: str, start_time: str, stop_time: str,
                     min_priority: int, min_capacity: float) -> tuple[bool, pd.DataFrame]:
        """
        Query OASIS for line availability and verify capacity
        """
        try:
            # Get credentials
            oasis_un = self._get_secret_string(self.OASIS_UN_SECRET)
            oasis_pw = self._get_secret_string(self.OASIS_PW_SECRET)
            
            # Download certificates
            self._download_certificates()
            
            payload = {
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
                'TS_TYPE': 'POINT_TO_POINT'
            }

            url = f'https://app.oasis.oati.com/OASIS/{provider}/data/{self.endpoint}'
            
            # Use session for request
            session = requests.Session()
            session.cert = (self.LOCAL_CERTIFICATE_PUBLIC, self.LOCAL_CERTIFICATE_PRIVATE)
            
            response = session.post(
                url,
                params=payload,
                verify=False,
                timeout=120
            )
            response.raise_for_status()
            
            # Parse response
            df = pd.read_csv(io.StringIO(response.content.decode('utf-8')), skiprows=10)
            df.columns = df.columns.str.replace('COLUMN_HEADERS=', '')

            conditions = (
                (df['NERC_CURTAILMENT_PRIORITY'] >= min_priority) &
                (df['TS_CLASS'] != 'SECONDARY') &
                (df['START_TIME'] <= start_time) &
                (df['STOP_TIME'] >= stop_time)
            )
            
            # Create a copy of the filtered DataFrame
            filtered_df = df.loc[conditions].copy()
            
            # Convert numeric columns to Python native types
            numeric_cols = filtered_df.select_dtypes(include=['float64', 'float32', 'int64', 'int32']).columns
            for col in numeric_cols:
                filtered_df.loc[:, col] = filtered_df[col].astype(float)
            
            # Calculate has_capacity
            has_capacity = filtered_df['CAPACITY'].min() >= min_capacity if not filtered_df.empty else False
            # has_capacity = 'yeah why not'

            # Convert to records
            df_records = filtered_df.to_dict(orient='records')
            
            return str(has_capacity), df_records
                            
            
        except Exception as e:
            self.logger.error(f"Failed to query OASIS for {provider} {source}->{sink}: {str(e)}")
            raise