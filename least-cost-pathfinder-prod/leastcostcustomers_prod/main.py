import functions_framework
from google.cloud import bigquery
import pandas as pd

def get_customer():
    """Fetches customer list from customer table."""
    client = bigquery.Client()
    query = """
        SELECT DISTINCT customer 
        FROM `data-analytics-prod.least_path.customers` 
    """

    try:
        df = client.query(query).to_dataframe()
        return {
            'customer': df['customer'].dropna().tolist()
        }
    except Exception as e:
        raise Exception(f"Query failed: {str(e)}")

@functions_framework.http
def main(request):
    try: 
        res = get_customer()
        return res, 200

    except Exception as e:
        return {'error': str(e)}, 500

