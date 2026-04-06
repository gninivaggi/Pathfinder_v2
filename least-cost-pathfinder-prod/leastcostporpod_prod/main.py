import functions_framework
from google.cloud import bigquery
import pandas as pd

def get_por_pod():
    """Fetches WECC calendar data from BigQuery for the specified date range."""
    client = bigquery.Client()
    query = """
        with por as (
            SELECT distinct(point_of_receipt)
            FROM `data-analytics-prod.oasis.offerings`
            where point_of_receipt is not null
                and point_of_receipt not in (
                    SELECT DISTINCT alternate_name
                    FROM `data-analytics-prod.least_path.name_mapping`
                )
        ),
        pod as (
            select distinct(point_of_delivery)
            FROM `data-analytics-prod.oasis.offerings`
            where point_of_delivery is not null
                and point_of_delivery not in (
                    SELECT DISTINCT alternate_name
                    FROM `data-analytics-prod.least_path.name_mapping`
                )
        )
        select *
        from por
        full outer join pod
        on por.point_of_receipt = pod.point_of_delivery
    """

    try:
        df = client.query(query).to_dataframe()
        return {
            'por': df['point_of_receipt'].dropna().tolist(),
            'pod': df['point_of_delivery'].dropna().tolist()
        }
    except Exception as e:
        raise Exception(f"Query failed: {str(e)}")

@functions_framework.http
def main(request):
    try: 
        res = get_por_pod()
        return res, 200

    except Exception as e:
        return {'error': str(e)}, 500

