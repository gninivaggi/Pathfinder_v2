# customer_rules.py

from typing import List, Dict, Tuple
import logging
from google.cloud import bigquery

class CustomerRules:
    """
    Process transmission lines based on customer-specific 6-NN access rules.
    A 6-NN line is defined as one with:
        - nerc_priority = 6
        - ts_class = 'NON-FIRM'
        - ts_type = 'NETWORK'
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.client = bigquery.Client()
        
    def _get_customer_providers(self, customer: str) -> List[str]:
        """
        Query BigQuery to get the list of providers a customer can use for 6-NN lines.
        """
        query = """
            SELECT DISTINCT network_transmission
            FROM `data-analytics-prod.least_path.customers`
            WHERE customer = @customer
        """
        
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("customer", "STRING", customer)
            ]
        )
        
        try:
            query_job = self.client.query(query, job_config=job_config)
            results = query_job.result()
            return [row.network_transmission for row in results]
        except Exception as e:
            self.logger.error(f"Error querying customer providers: {str(e)}")
            raise
            
    def _is_6nn_line(self, line: Dict) -> bool:
        """Check if a line matches 6-NN criteria."""
        # return (line.get('nerc_priority') == 6 and
        #         line.get('ts_class', '').lower() == 'non-firm' and
        #         line.get('ts_type', '').lower() == 'network')
        return (line.get('nerc_priority') == 6)
    
    # def apply_customer_rules(self, customer: str, lines: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
    #     """
    #     Apply customer-specific rules to transmission lines.
        
    #     Args:
    #         customer (str): Customer identifier
    #         lines (List[Dict]): List of transmission line dictionaries
            
    #     Returns:
    #         Tuple[List[Dict], List[Dict]]: (filtered_lines, removed_lines)
    #     """
    #     # If customer is GPM, remove all 6NN lines
    #     if customer == "GPM":
    #         filtered_lines = []
    #         removed_lines = []
    #         for line in lines:
    #             if self._is_6nn_line(line):
    #                 removed_lines.append(line)
    #             else:
    #                 filtered_lines.append(line)
    #         return filtered_lines, removed_lines
            
    #     try:
    #         # Get providers the customer can use for 6-NN
    #         allowed_providers = self._get_customer_providers(customer)
            
    #         filtered_lines = []
    #         removed_lines = []
            
    #         for line in lines:
    #             if self._is_6nn_line(line):
    #                 if line.get('provider') in allowed_providers:
    #                     filtered_lines.append(line)
    #                 else:
    #                     removed_lines.append(line)
    #             else:
    #                 filtered_lines.append(line)
                    
    #         return filtered_lines, removed_lines
            
    #     except Exception as e:
    #         self.logger.error(f"Error applying customer rules: {str(e)}")
    #         raise

    """
    Also removing WALC 7 network modification lines
    """
    def apply_customer_rules(self, customer: str, lines: List[Dict]) -> Tuple[List[Dict], List[Dict]]:
        """
        Apply customer-specific rules to transmission lines.
        
        Args:
            customer (str): Customer identifier
            lines (List[Dict]): List of transmission line dictionaries
            
        Returns:
            Tuple[List[Dict], List[Dict]]: (filtered_lines, removed_lines)
        """
        # First, filter out WALC provider lines with nerc_priority 7 and ts_type NETWORK_MODIFICATION
        initial_filtered_lines = []
        removed_lines = []
        
        for line in lines:
            if (line.get('provider') == 'WALC' and 
                line.get('nerc_priority') == 7 and 
                line.get('ts_type') == 'NETWORK_MODIFICATION'):
                removed_lines.append(line)
            else:
                initial_filtered_lines.append(line)
        
        # If customer is GPM, remove all 6NN lines
        if customer == "GPM":
            filtered_lines = []
            for line in initial_filtered_lines:
                if self._is_6nn_line(line):
                    removed_lines.append(line)
                else:
                    filtered_lines.append(line)
            return filtered_lines, removed_lines
                
        try:
            # Get providers the customer can use for 6-NN
            allowed_providers = self._get_customer_providers(customer)
            
            filtered_lines = []
            
            for line in initial_filtered_lines:
                if self._is_6nn_line(line):
                    if line.get('provider') in allowed_providers:
                        filtered_lines.append(line)
                    else:
                        removed_lines.append(line)
                else:
                    filtered_lines.append(line)
                    
            return filtered_lines, removed_lines
            
        except Exception as e:
            self.logger.error(f"Error applying customer rules: {str(e)}")
            raise