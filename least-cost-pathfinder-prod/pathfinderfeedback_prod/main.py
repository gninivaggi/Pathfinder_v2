import json
import uuid
import datetime
from google.cloud import bigquery
from flask import jsonify

# Initialize BigQuery client
client = bigquery.Client()

# Set your project and dataset information
PROJECT_ID = "data-analytics-prod"
DATASET_ID = "least_path"
TABLE_ID = "path_feedback"
TABLE_REF = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_ID}"

def path_feedback(request):
    """
    Cloud Function to receive and store feedback on transmission paths.
    
    Args:
        request (flask.Request): HTTP request object containing feedback data
        
    Returns:
        flask.Response: HTTP response
    """
    try:
        # Get request data
        request_json = request.get_json(silent=True)
        
        if not request_json:
            return jsonify({"status": "error", "message": "No JSON data provided"}), 400
        
        # Extract required fields
        required_fields = ["path", "rating"]
        for field in required_fields:
            if field not in request_json:
                return jsonify({"status": "error", "message": f"Missing required field: {field}"}), 400
        
        # Extract path data
        path = request_json.get("path")
        
        if not path:
            return jsonify({"status": "error", "message": "Empty path data"}), 400
            
        # Generate feedback ID
        feedback_id = str(uuid.uuid4())
        
        # Extract other fields with defaults
        rating = bool(request_json.get("rating"))
        comment = request_json.get("comment")
        user_id = request_json.get("user_id", "anonymous")
        request_params = request_json.get("request_params")
        
        # Get current timestamp
        timestamp = datetime.datetime.now()
        
        # Extract source/sink from path (assuming first entry in path array has por/pod fields)
        por = None
        pod = None
        path_cost = 0.0
        
        if isinstance(path, list) and len(path) > 0:
            path_item = path[0]
            
            # Case 1: Path is the full valid_paths structure
            if "path" in path_item and isinstance(path_item["path"], list) and len(path_item["path"]) > 0:
                path_segments = path_item["path"]
                
                # Get POR from first segment
                first_segment = path_segments[0]
                por = first_segment.get("por")
                
                # Get POD from last segment
                last_segment = path_segments[-1]
                pod = last_segment.get("pod")
                
                # Get total path cost
                path_cost = path_item.get("cost", 0.0)
            
            # Case 2: Path is a direct array of path segments
            elif "por" in path_item:
                path_segments = path
                
                # Get POR from first segment
                first_segment = path_segments[0]
                por = first_segment.get("por")
                
                # Get POD from last segment
                last_segment = path_segments[-1]
                pod = last_segment.get("pod")
                
                # For direct path segments, we might need to calculate total cost
                path_cost = sum(segment.get("cost", 0) for segment in path_segments)
        
        # Log what we're processing for debugging
        print(f"Processing feedback with POR: {por}, POD: {pod}, Cost: {path_cost}")
        
        # Prepare row for insertion
        row = {
            "feedback_id": feedback_id,
            "timestamp": timestamp.isoformat(),
            "rating": rating,
            "comment": comment,
            "user_id": user_id,
            "por": por,
            "pod": pod,
            "path_cost": path_cost,
            "path_data": json.dumps(path),
            "request_params": json.dumps(request_params) if request_params else None
        }
        
        # Insert into BigQuery
        errors = client.insert_rows_json(TABLE_REF, [row])
        
        if errors:
            return jsonify({"status": "error", "message": f"BigQuery insertion error: {errors}"}), 500
        
        return jsonify({
            "status": "success", 
            "feedback_id": feedback_id,
            "message": "Feedback recorded successfully"
        }), 200
        
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500