# powerstations_client.py

import pandas as pd 
import requests
import logging
from datetime import datetime

class PowerStationClient:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self._subscription_key = "c2df6b4c3d2a418aa1ade968fd98cf9b"
        
    def get_positions(self, date: datetime) -> tuple[pd.DataFrame, bool]:
        """
        Fetch transmission positions from PowerStation for a single date
        
        Args:
            date (datetime): Date to query positions for
            
        Returns:
            tuple: (DataFrame with position data, boolean indicating success)
        """
        try:
            date_str = date.strftime('%m/%d/%Y')
            url = ('https://crystalballsandbox.azure-api.net/dealrizz/CrystalBall/DealRizz/'
                  f'TransmissionPosition?flowDate={date_str}&timeZone=UTC&subscription-key={self._subscription_key}')
            
            self.logger.info(f"Querying PowerStation for date: {date_str}")
            
            # Single attempt with 45 second timeout
            response = requests.get(url, timeout=45)
            response.raise_for_status()
            
            data = response.json()
            df = pd.DataFrame(data)
            
            self.logger.info(f"Retrieved {len(df)} positions for date: {date_str}")
            return df, True
            
        except requests.RequestException as e:
            self.logger.warning(f"PowerStation API request failed for date {date_str}: {str(e)}")
            return pd.DataFrame(), False
        except Exception as e:
            self.logger.warning(f"Error processing PowerStation data for date {date_str}: {str(e)}")
            return pd.DataFrame(), False