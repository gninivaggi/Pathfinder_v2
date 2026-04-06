"""
ADDED CUSTOMER NAME AND CODE SUPPORT
ALSO ADDED SAVING TO DB
"""

import functions_framework
import requests
from google.cloud import storage
from typing import Dict, List
from tsr_builder import get_tsr_builder, NitsReservation
from google.cloud import secretmanager
from google.cloud import bigquery
from capacity_validation import OasisLineQuery
import datetime
import json
import uuid

# Configuration
PROJECT = 'data-analytics-prod'
HOME = '.'
BUCKET = 'data-analytics-nonprod'

trans_tool_un_path = 'projects/296045995294/secrets/trans_tool_username/versions/latest'
# trans_tool_pw_path = 'projects/296045995294/secrets/trans_tool_password/versions/latest'
trans_tool_pw_path = 'projects/296045995294/secrets/trans_tool_password_demo/versions/latest'
trans_tool_cert_gcp = 'webtrader/cert/TransToolGE_cert.pem'
trans_tool_cert_local = f'{HOME}/TransToolGE_cert.pem'

def get_secret_string(path: str) -> str:
    """Get secret"""
    client = secretmanager.SecretManagerServiceClient()
    response = client.access_secret_version(name=path)
    secret_string = response.payload.data.decode('utf-8')
    return secret_string

def download_blob(bucket_name: str, source: str, destination: str) -> None:
    """Download certificate files from GCS"""
    storage_client = storage.Client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(source)
    blob.download_to_filename(destination)

def send_tsr(tsr_string: str, provider: str, username, password, endpoint_type) -> str:
    """Send TSR string to OASIS API"""
    url = f"https://demoapp.oasis.oati.com/OASIS/{provider}/data/{endpoint_type}?"
    # url = f"https://app.oasis.oati.com/OASIS/{provider}/data/{endpoint_type}?" 
    
    headers = {
        'Content-Type': 'text/x-oasis-csv',
        'Content-Length': str(len(tsr_string))
    }

    print('Sending reservation request')
    response = requests.post(
        url,
        params={'user': username, 'passwd': password},
        cert = trans_tool_cert_local,
        data=tsr_string.encode('utf-8'),
        headers=headers,
        verify=False,
        timeout=120
    )
    
    response.raise_for_status()
    return response.text

def build_and_send_tsr(params: Dict, username, password) -> str:
    """Build and send a single TSR request"""
    print(f"Parameters being sent to TSR builder: {params}")
    builder = get_tsr_builder(params)
    tsr_string = builder.build_tsr(params)

    # Determine endpoint based on builder type
    if isinstance(builder, NitsReservation):
        endpoint = "NewNITSRequest"
    else:
        endpoint = "transrequest"

    return send_tsr(tsr_string, params['provider'], username, password, endpoint)

def process_single_line(request_json: Dict, username, password) -> str:
    """Process a single line reservation request"""
    # Ensure customer_name is present
    if 'customer_name' not in request_json:
        return {'error': 'customer_name is required'}, 400
    
    return build_and_send_tsr(request_json, username, password)

def process_full_path(request_json: Dict, username, password) -> Dict:
    """Process full path reservation request"""
    print("Starting process_full_path")
    
    results = {
        'skipped_lines': [],
        'successful_reservations': [],
        'failed_reservations': [],
        'oasis_responses': []
    }

    # Filter lines that need reservation
    lines_to_reserve = [line for line in request_json['lines'] if 'aref' not in line or line['aref'] is None]
    results['skipped_lines'] = [line for line in request_json['lines'] if 'aref' in line and line['aref'] is not None]
    print(f"Lines to reserve: {len(lines_to_reserve)}")

    # Check if all lines have their own customer_name
    all_lines_have_customer = all('customer_name' in line for line in lines_to_reserve)
    
    # If not all lines have customer_name, ensure it's at the request level
    if not all_lines_have_customer and 'customer_name' not in request_json:
        print("Error: Not all lines have customer_name and no request-level customer_name")  # Fixed typo: rint -> print
        return {
            'status': 'error',
            'error': 'customer_name must be provided either at the request level or for each line'
        }, 400

    # Check for 7F Rule inconsistency
    redirect_inconsistency = any(
        line.get('redirect') is False and 
        line.get('notes') is not None and # NEW ADDITION
        "7F Rule applied" in line.get('notes', '')
        for line in lines_to_reserve
    )
    if redirect_inconsistency:
        print("Error: Found lines with 7F Rule applied but redirect not set to true")
        return {
            'status': 'error',
            'error': 'Please review submission - one or more lines have not specified a position to redirect.'
        }, 401

    # Process each line
    for i, line in enumerate(lines_to_reserve):  # Fixed: Added enumerate()
        print(f"Processing line {i}")

        if 'customer_name' not in line and 'customer_name' not in request_json:
            print("Missing customer_name")
            results['failed_reservations'].append({
                'line': line,
                'error': "Missing customer_name (must be specified either at line level or request level)"
            })
            continue

        line_params = {
            'customer_name': line.get('customer_name', request_json.get('customer_name')),
            'provider': line['provider'],
            'path': line['path'],
            'point_of_receipt': line['point_of_receipt'],
            'point_of_delivery': line['point_of_delivery'],
            'start_time': request_json['start_time'],
            'stop_time': request_json['stop_time'],
            'service_increment': request_json['service_increment'],
            'ts_class': line['ts_class'],
            'ts_type': line['ts_type'],
            # 'preconfirmed': request_json['preconfirmed'],
            'preconfirmed': line.get('preconfirmed', request_json.get('preconfirmed', '')),
            'capacity_requested': request_json['capacity_requested'],
            'bid_price': line['bid_price'],
            'ts_period': line['ts_period'],
            'ts_window': line['ts_window'],
            # 'ts_subclass': line['ts_subclass']
            'ts_subclass': '' if line['ts_subclass'] is None or str(line['ts_subclass']).lower() == 'none' else line['ts_subclass'],
            'application_ref': line.get('application_ref', '')
        }
        print(f"Parameters created")

        # Add optional parameters if they exist
        for param in ['source', 'sink', 'redirect', 'nits_flag']:
            if param in line:
                line_params[param] = line[param]
        
        # Add selected_aref if this is a redirect request and the parameter exists
        if 'redirect' in line and line['redirect'] and 'selected_aref' in line:
            line_params['selected_aref'] = line['selected_aref']

        print("Calling build_and_send_tsr")

        try:
            response = build_and_send_tsr(line_params, username, password)
            print("Line succeeded")
            results['successful_reservations'].append(line)
            results['oasis_responses'].append({
                'line': line['path'],
                'response': response
            })
        except Exception as e:
            print(f"Error: {str(e)}")
            results['failed_reservations'].append({
                'line': line,
                'error': str(e)
            })

    print("Completed process_full_path")
    return {
        'status': 'complete',
        'summary': {
            'total_lines': len(request_json['lines']),
            'skipped': len(results['skipped_lines']),
            'successful': len(results['successful_reservations']),
            'failed': len(results['failed_reservations'])
        },
        'details': results
    }

def save_request_to_bigquery(request_json, response_data):
    client = bigquery.Client()
    table_id = "data-analytics-nonprod.least_path.reservation_requests"
    
    # Prepare to insert multiple rows
    rows_to_insert = []
    
    # For full path mode, create one row per line
    if request_json.get('mode') == 'full_path' and 'lines' in request_json:

        # Generate a unique request group ID for this batch
        request_group_id = f"{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}-{str(uuid.uuid4())[:8]}"

        # Get common fields that apply to all lines
        common_fields = {
            "request_timestamp": datetime.datetime.now().isoformat(),
            "request_mode": request_json.get('mode', 'full_path'),
            "user_email": request_json.get('user_email', ''),
            "start_time": request_json.get('start_time', ''),
            "stop_time": request_json.get('stop_time', ''),
            "service_increment": request_json.get('service_increment', ''),
            # "preconfirmed": request_json.get('preconfirmed', ''),
            "capacity_requested": request_json.get('capacity_requested', ''),
            "request_group_id": request_group_id
        }
        
        # Process each line in the request
        for line in request_json['lines']:
            row = common_fields.copy()  # Start with common fields
            
            # Add customer_name from line or from request level
            row['customer_name'] = line.get('customer_name', request_json.get('customer_name', ''))
            
            # Add all line-specific fields
            for field in ['provider', 'path', 'point_of_receipt', 'point_of_delivery',
                         'ts_class', 'ts_type', 'bid_price', 'ts_period', 'ts_window',
                         'ts_subclass', 'source', 'sink', 'redirect', 'selected_aref', 'preconfirmed']:
                row[field] = line.get(field, '')

            if 'redirect' in line:
                row['redirect'] = bool(line['redirect'])
            else:
                row['redirect'] = False
            
            # Add the position_aref field if this line has an aref
            if 'aref' in line and line['aref']:
                row['position_aref'] = line['aref']
            
            # Check if this is a skipped line (has an existing position)
            if 'aref' in line and line['aref']:
                line_response = {
                    "status": "skipped",
                    "message": "Existing position - did not attempt to reserve",
                    "position_id": line.get('aref')
                }
            else:
                # For lines that were attempted
                # Extract key identifiers for matching
                provider = line.get('provider', '')
                por = line.get('point_of_receipt', '')
                pod = line.get('point_of_delivery', '')
                
                line_response = {
                    "status": "unknown",
                    "message": "No specific response found"
                }
                
                # First, check if this line matches any in skipped_lines (double-check)
                if 'details' in response_data and 'skipped_lines' in response_data['details']:
                    if response_data['details']['skipped_lines'] is not None:
                        for skipped in response_data['details']['skipped_lines']:
                            skipped_provider = skipped.get('provider', '')
                            skipped_por = skipped.get('point_of_receipt', '')
                            skipped_pod = skipped.get('point_of_delivery', '')
                            
                            if (provider == skipped_provider and 
                                por == skipped_por and 
                                pod == skipped_pod):
                                line_response = {
                                    "status": "skipped",
                                    "message": "Existing position - did not attempt to reserve",
                                    "position_id": skipped.get('aref')
                                }
                                break

                # If not skipped, look for matching OASIS response
                if line_response["status"] == "unknown" and 'details' in response_data and 'oasis_responses' in response_data['details']:
                    if response_data['details']['oasis_responses'] is not None:
                        for resp in response_data['details']['oasis_responses']:
                            resp_line = resp.get('line', '')
                            
                            # Direct comparison between path and response line
                            if line.get('path', '') == resp_line:
                                
                                # Clean the response string
                                clean_response = resp.get('response', '')
                                if clean_response:
                                    clean_response = clean_response.replace('\r', ' ').replace('\n', ' ').strip()
                                
                                line_response = {
                                    "status": "attempted",
                                    "message": clean_response or "Empty response"
                                }
                                break
            
            # Convert the response object to a JSON string
            row['response_data'] = json.dumps(line_response)
            
            rows_to_insert.append(row)
    
    # For single line mode, create just one row
    else:
        single_response = {
            "status": "single_line",
            "full_response": "See request details"
        }
        
        row = {
            "request_timestamp": datetime.datetime.now().isoformat(),
            "request_mode": request_json.get('mode', 'single_line'),
            "user_email": request_json.get('user_email', ''),
            "response_data": json.dumps(single_response)
        }
        
        # Add all fields from request directly
        for field in ['customer_name', 'provider', 'path', 'point_of_receipt', 
                     'point_of_delivery', 'start_time', 'stop_time', 
                     'service_increment', 'ts_class', 'ts_type', 'preconfirmed',
                     'capacity_requested', 'bid_price', 'ts_period', 'ts_window', 
                     'ts_subclass', 'source', 'sink', 'redirect', 'selected_aref']:
            row[field] = request_json.get(field, '')
        
        rows_to_insert.append(row)
    
    # Insert all prepared rows
    errors = client.insert_rows_json(table_id, rows_to_insert)
    if errors:
        print(f"Error saving to BigQuery: {errors}")
        return False
    return True
    

@functions_framework.http
def handle_request(request):
    """Cloud Function entry point"""
    try:
        request_json = request.get_json()
        request_json.setdefault('user_email', 'test')

        # Map customer_code to customer_name at top level (for single line mode)
        if 'customer_code' in request_json and 'customer_name' not in request_json:
            request_json['customer_name'] = request_json['customer_code']

        # Map customer_code to customer_name for each line (for full_path mode)
        if request_json.get('mode') == 'full_path' and 'lines' in request_json:
            for line in request_json['lines']:
                if 'customer_code' in line and 'customer_name' not in line:
                    line['customer_name'] = line['customer_code']
        
        # Download certificates
        print('Downloading certificates')
        download_blob(bucket_name=PROJECT, source=trans_tool_cert_gcp, destination=trans_tool_cert_local)
        print('Certificate download completed')

        # Get username and password
        username = get_secret_string(trans_tool_un_path)
        password = get_secret_string(trans_tool_pw_path)

        # # Verify the capacity first
        # if request_json.get('verify_capacity', True):
        #     validate = OasisLineQuery()
        #     sufficient = validate.check_capacity(request_json)
        #     if not sufficient['validity']:
        #         # Format an error response with PORs and PODs without capacity
        #         error_message = "Insufficient capacity for the following lines:"
        #         for line in sufficient['incorrect_lines']:
        #             error_message += f"\n- From {line['POINT_OF_RECEIPT']} to {line['POINT_OF_DELIVERY']}: " \
        #                             f"Requested {line.get('CAPACITY_x', 'unknown')} MW, " \
        #                             f"Available {line.get('CAPACITY_y', 'unknown')} MW"
                
        #         print(error_message)

        #         error_response = {
        #             'status': 'error',
        #             'error': 'Capacity validation failed',
        #             'message': error_message,
        #             'details': {
        #                 'insufficient_lines': sufficient['incorrect_lines']
        #             }
        #         }
                
        #         return error_response, 402

        # Process based on mode
        if request_json.get('mode') == 'full_path':
            print('Processing full path')
            response = process_full_path(request_json, username, password)
        else:
            print('Processing single line')
            response = process_single_line(request_json, username, password)
        
        # Save to database
        save_request_to_bigquery(request_json, response)

        return response

    # Changed this here to still save to database
    except Exception as e:
        # error_response = {'error': str(e)}

        error_response = {
            'error': str(e),
            'status': 'error',
            'details': {
                'skipped_lines': [],
                'successful_reservations': [],
                'failed_reservations': [],
                'oasis_responses': []
            }
        }
        # Even save errors
        try:
            request_json = request.get_json() if request else {}
            save_request_to_bigquery(request_json, error_response)
        except:
            pass
        return error_response, 500

