# name_standardizer.py

from google.cloud import bigquery
import logging
import pandas as pd

class NameStandardizer:
    def __init__(self, project_id='data-analytics-prod'):
        """Initialize with BigQuery client and build name mapping."""
        self.client = bigquery.Client(project=project_id)
        self.logger = logging.getLogger(__name__)
        self._name_mapping = {}
        self._load_mapping()
        
    def _load_mapping(self):
        """Load name mapping from BigQuery table."""
        query = """
            SELECT
                alternate_name,
                general_name
            FROM `data-analytics-prod.least_path.name_mapping`
        """
        
        try:
            query_job = self.client.query(query)
            results = query_job.result()
            
            # Build mapping dictionary
            self._name_mapping = {row.alternate_name: row.general_name for row in results}
            self.logger.info(f"Loaded {len(self._name_mapping)} name mappings")
            
        except Exception as e:
            self.logger.error(f"Error loading name mapping: {str(e)}")
            raise
            
    def standardize_lines(self, lines):
        """
        Add standardized source and sink columns to the lines.
        
        Args:
            lines: List of dictionaries containing line information
            
        Returns:
            List of dictionaries with added standardized_source and standardized_sink fields
        """
        standardized_lines = []
        self.logger.info(f"Current name mappings: {self._name_mapping}")
        
        for line in lines:
            # Create new line dict with all original fields
            new_line = line.copy()
            
            # Add standardized source
            std_source = self._name_mapping.get(line['source'], line['source'])
            if std_source != line['source']:
                self.logger.info(f"Standardizing source: {line['source']} -> {std_source}")  # Add this
                
            # Add standardized sink    
            std_sink = self._name_mapping.get(line['sink'], line['sink'])
            if std_sink != line['sink']:
                self.logger.info(f"Standardizing sink: {line['sink']} -> {std_sink}")  # Add this
                
            new_line['standardized_source'] = std_source
            new_line['standardized_sink'] = std_sink
                
            standardized_lines.append(new_line)
            
        return standardized_lines

    def deduplicate_by_capacity(self, lines):
        """
        Deduplicate transmission lines by keeping only the highest capacity line
        when lines share identical values in the specified columns.

        Args:
            lines (list): List of dictionaries with transmission line data

        Returns:
            tuple: (deduplicated_lines, duplicate_lines)
        """
        # Convert list of dictionaries to DataFrame
        df = pd.DataFrame(lines)

        # Define the columns that determine if lines are duplicates
        duplicate_columns = [
            'provider', 'cost', 'nerc_priority', 'ts_class', 'ts_type', 'increment',
            'standardized_source', 'standardized_sink', 'ts_period', 'ts_window', 'ts_subclass'
        ]

        # Sort DataFrame by capacity in descending order
        df = df.sort_values('capacity', ascending=False)

        # Keep the first occurrence (highest capacity) for each unique combination
        deduplicated = df.drop_duplicates(subset=duplicate_columns, keep='first')

        # Identify duplicates (rows not in the deduplicated dataframe)
        duplicates = df[~df.index.isin(deduplicated.index)]

        # Log statistics
        self.logger.info(f"Original dataset: {len(df)} rows")
        self.logger.info(f"Deduplicated dataset: {len(deduplicated)} rows")
        self.logger.info(f"Duplicate rows removed: {len(duplicates)} rows")

        # Convert back to list of dictionaries
        deduplicated_lines = deduplicated.to_dict('records')
        duplicate_lines = duplicates.to_dict('records')

        return deduplicated_lines, duplicate_lines