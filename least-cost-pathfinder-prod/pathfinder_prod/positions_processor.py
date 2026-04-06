# positions_processor.py

import pandas as pd
from datetime import datetime, timedelta
import logging

class PositionProcessor:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def process_positions(self, df: pd.DataFrame, start: datetime, stop: datetime, min_capacity: float, customer: str = 'GPM') -> pd.DataFrame:
        """
        Process a single day of positions data.
        
        Args:
            df: Raw positions dataframe from PowerStation
            start: Start time in UTC
            stop: Stop time in UTC
            min_capacity: Minimum required capacity
            
        Returns:
            Processed dataframe ready for path finding
        """
        try:
            # Filter positions by customer
            if 'CustomerCode' in df.columns:
                if customer == 'GPM':
                    customer_filter = df['CustomerCode'] == 'GPM'
                else:
                    customer_filter = df['CustomerCode'].isin(['GPM', customer])
                df = df[customer_filter]
                if df.empty:
                    return pd.DataFrame()

            start_hour = str(int(start.strftime('%H')) + 1)
            stop_hour = str(int(stop.strftime('%H')) + 1)
            
            # Select and rename columns
            positions = df[['AssignmentRef', 'Provider', 'PathName', 'PointOfReceipt',
                          'PointOfDelivery', 'NERCcurtailmentPriority', 'TSClass', 'TSType']].join(df.loc[:, start_hour:stop_hour])
            
            # Add notes column with default None
            positions['notes'] = None

            rename_cols = {
                'AssignmentRef': 'aref',
                'Provider': 'provider', 
                'PathName': 'name',
                'PointOfReceipt': 'source',
                'PointOfDelivery': 'sink',
                'NERCcurtailmentPriority': 'nerc_priority',
                'TSClass': 'ts_class',
                'TSType': 'ts_type'
            }
            positions = positions.rename(columns=rename_cols)
            
            # Calculate minimum capacity across time window
            positions['capacity'] = positions.loc[:, start_hour:stop_hour].min(axis=1)
            positions = positions.drop(columns=[str(i) for i in range(int(start_hour), int(stop_hour) + 1)])
            
            # Add cost column
            positions['cost'] = 0
            
            # Filter data
            positions = positions[
                (positions['capacity'] >= min_capacity) &
                (positions['capacity'].notna()) &
                (positions['sink'] != '') &
                (positions['source'] != '')
            ]

            
            return positions.reset_index(drop=True)
            
        except Exception as e:
            self.logger.error(f"Error processing positions: {str(e)}")
            raise

    def process_multiday_positions(self, dfs: list[pd.DataFrame], start: datetime, stop: datetime, min_capacity: float, customer: str = 'GPM') -> pd.DataFrame:
        """
        Process multiple days of position data.
        
        Args:
            dfs: List of daily position dataframes
            start: Overall start time
            stop: Overall stop time
            min_capacity: Minimum required capacity
            
        Returns:
            Combined and processed dataframe
        """
        try:
            if not dfs:
                return pd.DataFrame()
            
            # Filter positions by customer - keep only the specified customer and GPM
            filtered_dfs = []
            for df in dfs:
                if 'CustomerCode' in df.columns:
                    if customer == 'GPM':
                        customer_filter = df['CustomerCode'] == 'GPM'
                    else:
                        customer_filter = df['CustomerCode'].isin(['GPM', customer])
                    filtered_df = df[customer_filter]
                    if not filtered_df.empty:
                        filtered_dfs.append(filtered_df)
                else:
                    filtered_dfs.append(df)  # If no CustomerCode column, keep all
            
            dfs = filtered_dfs
            if not dfs:
                return pd.DataFrame()

            if len(dfs) == 1:
                return self.process_positions(dfs[0], start, stop, min_capacity, customer)
                
            # Process first day (start_hour to end of day)
            first_day = self._process_first_day(dfs[0], start)
            
            # Process last day (start of day to stop_hour)
            last_day = self._process_last_day(dfs[-1], stop)
            
            # Process middle days (full days)
            middle_days = []
            for df in dfs[1:-1]:
                day = self._process_full_day(df)
                middle_days.append(day)
            
            # Combine all days
            all_days = [first_day] + middle_days + [last_day]
            combined = self._merge_days(all_days)
            
            # Apply final filtering
            result = combined[combined['capacity'] >= min_capacity].reset_index(drop=True)
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error processing multiple days: {str(e)}")
            raise
            
    def _process_first_day(self, df: pd.DataFrame, start: datetime) -> pd.DataFrame:
        """Process first day from start hour to end of day."""
        positions = df[['AssignmentRef', 'Provider', 'PathName', 'PointOfReceipt',
                       'PointOfDelivery', 'NERCcurtailmentPriority', 'TSClass', 'TSType']]
        
        start_col = str(int(start.strftime('%H')) + 1) if start.strftime('%H') != '23' else '24'
        positions = positions.join(df.loc[:, start_col:'24'])        
        
        rename_cols = {
            'AssignmentRef': 'aref',
            'Provider': 'provider', 
            'PathName': 'name',
            'PointOfReceipt': 'source',
            'PointOfDelivery': 'sink',
            'NERCcurtailmentPriority': 'nerc_priority'
        }
        positions = positions.rename(columns=rename_cols)
        
        # Calculate minimum capacity across available hours
        hour_cols = [str(i) for i in range(int(start_col), 25)]
        positions['capacity'] = positions[hour_cols].min(axis=1)
        positions = positions.drop(columns=hour_cols)
        positions['cost'] = 0
        
        return positions[
            (positions['capacity'].notna()) &
            (positions['sink'] != '') &
            (positions['source'] != '')
        ]
    
    def _process_last_day(self, df: pd.DataFrame, stop: datetime) -> pd.DataFrame:
        """Process last day from start of day to stop hour."""
        positions = df[['AssignmentRef', 'Provider', 'PathName', 'PointOfReceipt',
                       'PointOfDelivery', 'NERCcurtailmentPriority', 'TSClass', 'TSType']]

        # Convert 24-hour format to 1-24 format
        stop_col = str(int(stop.strftime('%H')) + 1) if stop.strftime('%H') != '23' else '24'
        positions = positions.join(df.loc[:, '1':stop_col])
        
        rename_cols = {
            'AssignmentRef': 'aref',
            'Provider': 'provider', 
            'PathName': 'name',
            'PointOfReceipt': 'source',
            'PointOfDelivery': 'sink',
            'NERCcurtailmentPriority': 'nerc_priority'
        }
        positions = positions.rename(columns=rename_cols)
        
        # Calculate minimum capacity across available hours
        hour_cols = [str(i) for i in range(1, int(stop_col) + 1)]
        positions['capacity'] = positions[hour_cols].min(axis=1)
        positions = positions.drop(columns=hour_cols)
        positions['cost'] = 0
        
        return positions[
            (positions['capacity'].notna()) &
            (positions['sink'] != '') &
            (positions['source'] != '')
        ]
    
    def _process_full_day(self, df: pd.DataFrame) -> pd.DataFrame:
        """Process a full day's data."""
        positions = df[['AssignmentRef', 'Provider', 'PathName', 'PointOfReceipt',
                       'PointOfDelivery', 'NERCcurtailmentPriority', 'TSClass', 'TSType']]
        positions = positions.join(df.loc[:, '1':'24'])
        
        rename_cols = {
            'AssignmentRef': 'aref',
            'Provider': 'provider', 
            'PathName': 'name',
            'PointOfReceipt': 'source',
            'PointOfDelivery': 'sink',
            'NERCcurtailmentPriority': 'nerc_priority'
        }
        positions = positions.rename(columns=rename_cols)
        
        # Calculate minimum capacity across all hours
        hour_cols = [str(i) for i in range(1, 25)]
        positions['capacity'] = positions[hour_cols].min(axis=1)
        positions = positions.drop(columns=hour_cols)
        positions['cost'] = 0
        
        return positions[
            (positions['capacity'].notna()) &
            (positions['sink'] != '') &
            (positions['source'] != '')
        ]
    
    def _merge_days(self, dfs: list[pd.DataFrame]) -> pd.DataFrame:
        """Merge multiple days of positions data."""
        if not dfs:
            return pd.DataFrame()
            
        result = dfs[0]
        for df in dfs[1:]:
            result = pd.merge(
                result, df,
                on=['aref', 'provider', 'name', 'source', 'sink'],
                how='left'
            )

            # Handle capacity merge
            result['capacity'] = result[['capacity_x', 'capacity_y']].min(axis=1)
            result.drop(['capacity_x', 'capacity_y'], axis=1, inplace=True)
            
            # Handle cost columns
            if 'cost_x' in result.columns and 'cost_y' in result.columns:
                result.drop(['cost_x', 'cost_y'], axis=1, inplace=True)
            result['cost'] = 0  # Reset cost after merge
            
            # Keep one copy of nerc_priority
            if 'nerc_priority_y' in result.columns:
                result.drop('nerc_priority_y', axis=1, inplace=True)
            if 'nerc_priority_x' in result.columns:
                result.rename(columns={'nerc_priority_x': 'nerc_priority'}, inplace=True)
                
            result['cost'] = 0  # Reset cost after merge
        
        return result.reset_index(drop=True)