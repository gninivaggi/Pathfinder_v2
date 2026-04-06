# main.py
"""
ADDING NETWORK RULES
"""

import functions_framework
from line_extraction import TransmissionQuery
from powerstations_client import PowerStationClient
from positions_processor import PositionProcessor
from path_algorithm import PathFindingAlgorithm
from oasis_query import OasisLineQuery
from path_validator import PathValidator
from yen_algorithm import YenAlgorithm
from rule_7f import Rule7FProcessor
from name_standardizer import NameStandardizer
from path_filters import PathFilter
from customer_rules import CustomerRules
from network_rule_processor import NetworkRuleProcessor
from path_sorter import sort_paths_by_trader_priorities
from remove_lines import remove_offerings
from datetime import datetime, timedelta
import json
import numpy as np
import logging
import time
from google.cloud import bigquery

def get_user_email_from_header(request):
    """Extract user email from X-Endpoint-API-UserInfo header"""
    user_info_header = request.headers.get('x-endpoint-api-userinfo')
    
    if not user_info_header:
        print("No user info header found")
        return None
        
    try:
        # Fix padding issues in base64 string
        import base64
        
        # Add padding if needed
        padding_needed = len(user_info_header) % 4
        if padding_needed:
            user_info_header += '=' * (4 - padding_needed)
            
        # Handle URL-safe base64 encoding if present
        user_info_header = user_info_header.replace('-', '+').replace('_', '/')
        
        # Decode the properly padded string
        decoded_info = base64.b64decode(user_info_header).decode('utf-8')
        user_info = json.loads(decoded_info)
        
        # Return user email
        email = user_info.get('email')
        if email:
            print(f"Successfully extracted email: {email}")
            return email
        else:
            print("No email found in decoded user info")
            return None
            
    except Exception as e:
        print(f"Error extracting user email: {str(e)}")
        return None

def rename_source_sink_fields(path_dict):
    """
    Recursively rename 'source' and 'sink' fields to 'por' and 'pod' in the path dictionary.
    """
    if isinstance(path_dict, dict):
        # Create new dict to avoid modifying while iterating
        renamed = {}
        for key, value in path_dict.items():
            if key == 'source':
                renamed['por'] = value
            elif key == 'sink':
                renamed['pod'] = value
            elif key == 'standardized_source':
                renamed['standardized_por'] = value
            elif key == 'standardized_sink':
                renamed['standardized_pod'] = value
            else:
                # Recursively process nested dictionaries
                renamed[key] = rename_source_sink_fields(value)
        return renamed
    elif isinstance(path_dict, list):
        # Recursively process lists
        return [rename_source_sink_fields(item) for item in path_dict]
    else:
        return path_dict

def log_execution_to_database(request_params, user_id, result, error=None):
    """
    Log execution details to BigQuery database.
    
    Args:
        request_params (dict): The request parameters
        user_id (str): The user ID who made the request
        result (dict): The result of the execution
        error (str, optional): Any error that occurred
    """
    try:
        # Create a dedicated client for logging to nonprod
        log_client = bigquery.Client(project='data-analytics-nonprod')
        
        # Create table reference (update dataset name if needed)
        table_ref = log_client.dataset("least_path").table("program_executions")
        
        # Prepare row data
        row = {
            "request_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_id": user_id,
            "request_params": json.dumps(request_params),
            "result": json.dumps(result) if result else None,
            "error": error,
            "paths_found": len(result.get('valid_paths', [])) if result and 'valid_paths' in result else 0,
            "status": "error" if error else "success"
        }
        
        # Insert row
        errors = log_client.insert_rows_json(table_ref, [row])
        
        if errors:
            logging.error(f"Error logging execution to database: {errors}")
        else:
            logging.info("Successfully logged execution to database")
            
    except Exception as e:
        # Log error but don't raise to avoid impacting the main function
        logging.error(f"Failed to log execution to database: {str(e)}", exc_info=True)

@functions_framework.http
def path_finder(request):
    """HTTP Cloud Function for finding transmission paths."""
    try:
        logging.info("Starting path finder function")
        
        # Parse request data
        request_json = request.get_json(silent=True)
        if not request_json:
            return {'error': 'No JSON data provided'}, 400

        trader = get_user_email_from_header(request)

        logging.info(f"Received request parameters: {request_json}")

        # Extract parameters - removed subscription_key from required params  
        required_params = [
            'start_time', 'stop_time', 'increment', 
            'min_capacity', 'min_priority',
            'por', 'pod', 'customer'  
        ]
        if not all(param in request_json for param in required_params):
            return {'error': f'Missing required parameters. Required: {required_params}'}, 400
            
        # Get remove_6nn parameter with default value of False
        remove_6nn = request_json.get('remove_6nn', False)
        
        # Get available lines from BigQuery
        logging.info("Querying BigQuery for available lines")
        query_client = TransmissionQuery()
        connection_status, connection_info = query_client.test_connection()
        if not connection_status:
            return {'error': f'Failed to connect to BigQuery: {connection_info}'}, 500

        market_lines = query_client.get_offerings(
            start_time=request_json['start_time'],
            stop_time=request_json['stop_time'],
            increment=request_json['increment'],
            min_capacity=float(request_json['min_capacity']),
            min_priority=int(request_json['min_priority'])
        )
        logging.info(f"Retrieved {len(market_lines)} paths from BigQuery")

        # Remove lines, if any are specified
        lines_to_remove = request_json.get('lines_to_remove', False)
        if lines_to_remove:
            original_count = len(market_lines)
            market_lines = remove_offerings(market_lines, lines_to_remove)
            removed_count = original_count - len(market_lines)
            print(f"Removed {removed_count} lines from market offerings")

        # Parse start/stop times
        logging.info("Processing time parameters")
        start_time = datetime.strptime(request_json['start_time'].replace('UT', ''), '%Y%m%d%H%M%S')
        stop_time = datetime.strptime(request_json['stop_time'].replace('UT', ''), '%Y%m%d%H%M%S')

        # Get list of dates
        date_list = []
        current_date = start_time
        while current_date.date() <= stop_time.date():
            date_list.append(current_date)
            current_date += timedelta(days=1)

        # Get positions
        logging.info("Retrieving positions from PowerStation")
        position_client = PowerStationClient()
        position_data = []
        positions_retrieved = True

        for date in date_list:
            logging.info(f"Getting positions for date: {date}")
            df, success = position_client.get_positions(date)
            if not success:
                positions_retrieved = False
            if not df.empty:
                position_data.append(df)

        # Initialize name standardizer
        name_standardizer = NameStandardizer()
        
        # Standardize market lines
        market_lines = name_standardizer.standardize_lines(market_lines)

        # CHANGE: Initialize NetworkRuleProcessor
        network_processor = NetworkRuleProcessor()
        
        # CHANGE: Get standardized sink for pre-processing
        standardized_sink = name_standardizer._name_mapping.get(
            request_json['pod'],
            request_json['pod']
        )
        
        # CHANGE: Pre-process market lines to filter out invalid network lines
        logging.info("Pre-processing market lines for network rule")
        market_lines, removed_network_lines = network_processor.preprocess_network_lines(
            market_lines, 
            standardized_sink
        )
        logging.info(f"Network rule pre-processing removed {len(removed_network_lines)} market lines")


        """
        REMOVING DUPLICATES
        """
        
        # Remove duplicated paths due to the standardized source/sink mappings
        market_lines, removed_market_lines = name_standardizer.deduplicate_by_capacity(market_lines)
        print(f"Removed {len(removed_market_lines)} lines due to standardized source/sink mapping")

        # Process positions if we got any data
        if position_data:
            logging.info("Processing positions data")
            processor = PositionProcessor()
            processed_positions = processor.process_multiday_positions(
                position_data,
                start_time,
                stop_time,
                float(request_json['min_capacity']),
                request_json.get('customer', 'GPM')
            )

            arefs_to_remove = request_json.get('arefs_to_remove', False)
            if arefs_to_remove:
                num_arefs_initial = len(processed_positions)
                processed_positions = processed_positions[~processed_positions['aref'].isin(arefs_to_remove)]
                num_arefs_final = len(processed_positions)
                print(f"Removed {num_arefs_initial - num_arefs_final} positions from list")

            # Convert processed positions to list of dicts and standardize names
            processed_positions = name_standardizer.standardize_lines(
                processed_positions.to_dict(orient='records')
            )

            # CHANGE: Pre-process position lines to filter out invalid network lines
            logging.info("Pre-processing position lines for network rule")
            processed_positions, removed_position_network_lines = network_processor.preprocess_network_lines(
                processed_positions,
                standardized_sink
            )
            logging.info(f"Network rule pre-processing removed {len(removed_position_network_lines)} position lines")
            removed_network_lines.extend(removed_position_network_lines)

            # Apply 7-F rule to modify market line costs based on our positions
            logging.info("Applying 7-F rule to market lines")
            rule_processor = Rule7FProcessor()
            market_lines = rule_processor.apply_rule(
                position_lines=processed_positions,
                market_lines=market_lines
            )

            # Now combine the modified market lines with our positions
            paths = market_lines + processed_positions
            logging.info(f"Total combined paths: {len(paths)}")
        else:
            paths = market_lines
            logging.warning("No position data available - using only market lines")

        # Filter out 6NN lines if remove_6nn is True - now done once after combining all paths
        if remove_6nn:
            logging.info("Filtering out 6NN lines from combined paths")
            original_length = len(paths)
            paths = [
                path for path in paths 
                if not (
                    path.get('nerc_priority') == 6
                )
                
            ]
            logging.info(f"Removed {original_length - len(paths)} 6NN paths. {len(paths)} paths remaining")

        # Apply customer rules before path finding
        customer = request_json.get('customer', 'GPM')
        customer_processor = CustomerRules()
        paths, removed_6nn = customer_processor.apply_customer_rules(customer, paths)
        logging.info(f"Removed {len(removed_6nn)} 6-NN lines due to customer rules")

        # Find paths using new algorithm
        logging.info("Running improved Dijkstra algorithm")
        yen_finder = YenAlgorithm()
        try:
            start_time = time.perf_counter()  # Start timing

            # Standardize request source/sink
            standardized_source = name_standardizer._name_mapping.get(
                request_json['por'],
                request_json['por']
            )
            standardized_sink = name_standardizer._name_mapping.get(
                request_json['pod'],
                request_json['pod']
            )

            improved_path_results, improved_execution_time = yen_finder.find_k_shortest_paths(
                paths,
                standardized_source,
                standardized_sink,
                desired_paths=int(request_json.get('desired_paths', 4)),
                max_path_length=int(request_json.get('max_path_length', None)) if 'max_path_length' in request_json else None,
                max_attempts=int(request_json.get('max_attempts', None)) if 'max_attempts' in request_json else None
            )
            improved_execution_time = time.perf_counter() - start_time  # End timing
        except ValueError as e:
            logging.error(f"Improved path finding failed: {str(e)}")
            return {
                'status': 'error',
                'error': str(e),
                'error_type': 'no_capacity'
            }, 400

        # Apply filtering rules to the paths
        path_filter = PathFilter()
        improved_path_results = path_filter.filter_invalid_paths(improved_path_results)

        # CHANGE: Post-process to validate paths against the network rule
        logging.info("Post-processing paths for network rule")
        valid_paths, invalid_network_paths = network_processor.postprocess_paths(improved_path_results)
        logging.info(f"Network rule post-processing removed {len(invalid_network_paths)} paths")
        improved_path_results = valid_paths

        # # Validate paths
        # start_time = time.perf_counter()
        # logging.info("Validating paths with OASIS")
        # validator = PathValidator()
        # valid_paths, invalid_paths = validator.validate_paths(
        #     paths=improved_path_results,
        #     start_time=request_json['start_time'],
        #     stop_time=request_json['stop_time'],
        #     min_capacity=float(request_json['min_capacity'])
        # )
        # validation_time = time.perf_counter() - start_time

        # logging.info("Successfully completed path finding process")

        # Sort the paths
        improved_path_results = sort_paths_by_trader_priorities(improved_path_results)

        # Prepare response
        result = {
            'status': 'success',
            'valid_paths': improved_path_results
            # 'customer_removed_6nn': removed_6nn,
            # CHANGE: Add network rule information to the response
            # 'network_rule_removed_lines': len(removed_network_lines),
            # 'network_rule_invalid_paths': len(invalid_network_paths)
        }

        # Add warning if positions retrieval failed
        if not positions_retrieved:
            warning_message = ("Warning: position retrieval failed. Generated paths are not taking into "
                          "account our existing positions. Reserving and tagging lines is not recommended")
            logging.warning(warning_message)
            result['warning'] = warning_message

        # Need to rename source and sink to por and pod
        result = rename_source_sink_fields(result)

        # Log successful execution to database
        log_execution_to_database(request_json, trader, result)

        return result

    except Exception as e:
        logging.error(f"Error in path_finder: {str(e)}", exc_info=True)
        return {'error': str(e)}, 500