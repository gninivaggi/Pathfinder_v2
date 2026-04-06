# line_extraction.py

from google.cloud import bigquery
import pandas as pd
from datetime import datetime, timedelta
import logging
import functions_framework

class TransmissionQuery:
    def __init__(self, project_id='data-analytics-prod'):
        """Initialize BigQuery client for transmission queries"""
        self.client = bigquery.Client(project=project_id)
        # self.OFFERINGS_TABLE = '`data-analytics-prod.oasis.offerings`'
        self.OFFERINGS_TABLE = '`data-analytics-nonprod.test.offerings_test`'
        self.logger = logging.getLogger(__name__)

    def fetch_paths(self, start_time, stop_time, increment, min_capacity, min_priority):
        """
        Query BigQuery for available transmission paths based on given parameters
        
        Args:
            start_time (str): Start time in YYYYMMDDHHMMSSUT format
            stop_time (str): Stop time in YYYYMMDDHHMMSSUT format
            increment (str): Service increment (HOURLY, DAILY, etc)
            min_capacity (float): Minimum required capacity
            min_priority (int): Minimum NERC priority
            
        Returns:
            list: List of dictionaries containing path information
        """

        query = """
            SELECT
                PATH_NAME AS name,
                SELLER_CODE AS provider,
                POINT_OF_RECEIPT AS source,
                POINT_OF_DELIVERY AS sink,
                CAPACITY AS capacity,
                OFFER_PRICE*UNIT_ADJUSTMENT*INCREMENT_ADJUSTMENT AS cost,
                NERC_CURTAILMENT_PRIORITY AS nerc_priority,
                TS_CLASS as ts_class,
                TS_TYPE as ts_type, 
                SERVICE_INCREMENT as increment,
                TS_PERIOD as ts_period,
                TS_WINDOW as ts_window,
                TS_SUBCLASS as ts_subclass,
                CAST(NULL AS STRING) as notes
            FROM
            (
                SELECT
                    *,
                    CASE OFFER_INCREMENT
                        WHEN "DAILY" THEN 1/24
                        WHEN "WEEKLY" THEN 1/(24*7)
                        WHEN "MONTHLY" THEN 1/(24*30)
                        WHEN "YEARLY" THEN 1/(24*365)
                        ELSE 1
                        END
                    AS INCREMENT_ADJUSTMENT,
                    IF(CONTAINS_SUBSTR(PRICE_UNITS, "KW"), 1000, 1) AS UNIT_ADJUSTMENT
                FROM
                (
                    SELECT
                        *,
                        ROW_NUMBER() OVER (PARTITION BY POSTING_REF ORDER BY TIME_OF_LAST_UPDATE DESC) AS update_rank
                    FROM {table}
                    WHERE
                        START_TIME <= "{start}" AND
                        STOP_TIME >= "{stop}" AND
                        NERC_CURTAILMENT_PRIORITY >= {min_priority} AND
                        SERVICE_INCREMENT = "{increment}" AND
                        POINT_OF_DELIVERY IS NOT NULL AND
                        POINT_OF_RECEIPT IS NOT NULL AND
                        (TS_SUBCLASS != 'LOSSES' OR TS_SUBCLASS IS NULL)
                )
                WHERE update_rank=1
            )
            WHERE capacity >= {min_capacity}
        """

        try:
            query_job = self.client.query(
                query.format(
                    table=self.OFFERINGS_TABLE,
                    start=start_time,
                    stop=stop_time,
                    increment=increment,
                    min_capacity=min_capacity,
                    min_priority=min_priority
                )
            )
            
            # Convert to list of dictionaries
            results = [dict(row) for row in query_job]
            self.logger.info(f"Successfully fetched {len(results)} paths from BigQuery")
            return results

        except Exception as e:
            self.logger.error(f"Error fetching paths from BigQuery: {str(e)}")
            raise

    def test_connection(self):
        """Test BigQuery connection with a simple query"""
        try:
            query = f"SELECT COUNT(*) as count FROM {self.OFFERINGS_TABLE}"
            query_job = self.client.query(query)
            result = next(iter(query_job))
            return True, result.count
        except Exception as e:
            return False, str(e)

    def get_offerings(self, start_time, stop_time, increment, min_capacity, min_priority):
        """
        General version of fetch paths. This one, given an arbitrary start and stop time, queries the database
        for each hourly interval and joins the tables to get an aggregate value of capacity available for lines
        """

        # Get start and stop datetime elements
        start_dt = datetime.strptime(start_time[:-2], '%Y%m%d%H%M%S')
        stop_dt = datetime.strptime(stop_time[:-2], '%Y%m%d%H%M%S')

        # Generate list of hourly intervals between start and stop time
        time_list = []
        current_time = start_dt
        while current_time <= stop_dt:
            time_list.append(current_time)
            current_time = current_time + timedelta(hours=1)

        # Fetch paths for the first interval
        print(f"Querying {time_list[0]} to {time_list[1]}")
        start_time_str = time_list[0].strftime('%Y%m%d%H%M%S') + 'UT'
        stop_time_str = time_list[1].strftime('%Y%m%d%H%M%S') + 'UT'
        paths = self.fetch_paths(start_time_str, stop_time_str, increment, min_capacity, min_priority)
        paths_df = pd.DataFrame(paths)

        # Return if queried with a one-hour interval
        if len(time_list) == 2:
            return paths

        # If greater than one hour, loop through successive intervals, query, and join tables (skip first set)
        join_cols = [col for col in paths_df.columns if col != 'capacity']
        for i in range(len(time_list) - 2):
            print(f"Querying {time_list[i+1]} to {time_list[i+2]}")
            # Fetch the next set of paths
            start_time_str = time_list[i+1].strftime('%Y%m%d%H%M%S') + 'UT'
            stop_time_str = time_list[i+2].strftime('%Y%m%d%H%M%S') + 'UT'
            paths1 = self.fetch_paths(start_time_str, stop_time_str, increment, min_capacity, min_priority)
            paths1_df = pd.DataFrame(paths1)

            # Merge the dataframes
            merged = pd.merge(
                paths_df, paths1_df,
                on=join_cols,
                how='inner',
                suffixes=('_1', '_2')  # so you can distinguish capacities
            )

            # Get min capacity and drop extra columns
            merged['capacity'] = merged[['capacity_1', 'capacity_2']].min(axis=1)
            merged.drop(['capacity_1', 'capacity_2'], axis=1, inplace=True)

            # set paths equal to the merged dataframe and run again
            paths_df = merged

        # Need to convert back to a dictionary before returning
        paths = paths_df.to_dict(orient='records')
        return paths