"""
ADDED CUSTOMER NAME TO CODE MAPPING
"""

from typing import Dict

CUSTOMER_NAME_TO_CODE = {
    "Kit_Carson": "KCEC",
    "Mountain_Parks": "MPEI",
    "UPI_PSCO": "UPI",
    "UPI_WACM": "UPI",
    "HCEA": "HCE",
    "Great_Falls": "GFMT",
    "ARPA": "ARPA",
    "GPM": "GPM",
    "Jicarilla": "JANP",
    "Acoma": "ACOE",
    "DMEA": "DMEA",
    "Raton_secondary": "Raton_secondary",
    "Aztec": "Aztec",
    "Raton": "Raton",
    "Benefiis_Health_Systems": "BENE",
    "City_of_Gallup": 'CYGA'
}

# Configuration
CUSTOMER_DUNS = {
    # From CSV file
    'KCEC': '002787489',
    'MPEI': '003869898',
    'UPI': '003898285',
    'HCE': '004775599',
    'GFMT': '060267093',
    'ARPA': '075743963',
    'GPM': '078847959',
    'JANP': '079439335',
    'ACOE': '809848922',
    'BENE': '963611012',
    'CYGA': '175342930',
    # Retain existing mappings
    'AZPS': '958982563', 
    'BHBE': '007920333',
    'BPAT': '959010968',
    'CRCM': '626896922',
    'EPE': '958836900',
    'IPCO': '006927271',
    'LDWP': '603080136',
    'NWMT': '112026278',
    'PNM': '959421595',
    'PPW': '926807744',
    'PSCO': '958842569',
    'SRP': '009011487',
    'SWPP': '077396224',
    'TSGT': '042634378',
    'WALC': '030957005',
    'TEPC': '006902704',
    'PSEI': '135008233',
    'CSU': '159091263',
    'BEPW': '456756543',
    'BHCT': '809024784',
    'DGT': '098814395',
    'LAPT': '139731186',
    'PRPA': '960097608'
}

PROVIDER_DUNS = {
    'NEVP': '959944406', 'AZPS': '958982563', 'BEPW': '456756543',
    'BHBE': '007920333', 'BHCT': '809024784', 'BPAT': '959010968',
    'CRCM': '626896922', 'DGT': '098814395', 'EPE': '958836900',
    'IPCO': '006927271', 'LAPT': '139731186', 'NWMT': '112026278',
    'PNM': '959421595', 'PPW': '926807744', 'PSCO': '958842569',
    'SRP': '009011487', 'SWPP': '077396224', 'TSGT': '042634378',
    'WALC': '030957005', 'TEPC': '006902704', 'PSEI': '135008233',
    'LDWP': '603080136', 'CSU': '159091263', 'PRPA': '960097608',
    'AVAT': '007943764'
}

def get_customer_code(customer_name: str) -> str:
    """
    Convert a customer full name to its code.
    Raises ValueError if the customer name is not recognized.
    """
    if customer_name in CUSTOMER_NAME_TO_CODE:
        return CUSTOMER_NAME_TO_CODE[customer_name]
    
    # If the input is already a code, return it (for backward compatibility)
    if customer_name in CUSTOMER_DUNS:
        return customer_name
        
    raise ValueError(f"Unknown customer name or code: {customer_name}")

# This covers the basic case, as well as instances where there is a source or sink
class BasicTSRBuilder:
    def build_tsr(self, params: Dict) -> str:
        """Build basic TSR string (includes handling source/sink)."""

        print(f"Parameters being sent to TSR builder: {params}")

        # Convert customer name to code if name is provided
        customer_code = get_customer_code(params['customer_name'])
        
        print(f"Building basic TSR for provider: {params['provider']}, path: {params.get('path', 'N/A')}")
        
        header = (
            f"VERSION=3.3\r\n"
            f"TEMPLATE=transrequest\r\n"
            f"OUTPUT_FORMAT=DATA\r\n"
            f"PRIMARY_PROVIDER_CODE={params['provider']}\r\n"
            f"PRIMARY_PROVIDER_DUNS={PROVIDER_DUNS.get(params['provider'], '')}\r\n"
            f"RETURN_TZ=UT\r\n"
            f"DATA_ROWS=1\r\n"
        )
        
        column_headers = (
            "COLUMN_HEADERS=CONTINUATION_FLAG,SELLER_CODE,SELLER_DUNS,CUSTOMER_CODE,"
            "CUSTOMER_DUNS,PATH_NAME,SOURCE,SINK,POINT_OF_RECEIPT,POINT_OF_DELIVERY,"
            "START_TIME,STOP_TIME,SERVICE_INCREMENT,TS_CLASS,TS_TYPE,PRECONFIRMED,"
            "CAPACITY_REQUESTED,BID_PRICE,TS_PERIOD,TS_WINDOW,TS_SUBCLASS\r\n"
        )
        
        data_row = (
            f"N,{params['provider']},{PROVIDER_DUNS.get(params['provider'], '')},"
            f"{customer_code},{CUSTOMER_DUNS[customer_code]},{params['path']},"
            f"{params.get('source', '')},{params.get('sink', '')},"
            f"{params['point_of_receipt']},{params['point_of_delivery']},"
            f"{params['start_time']},{params['stop_time']},{params['service_increment']},"
            f"{params['ts_class']},{params['ts_type']},{params['preconfirmed']},"
            f"{params['capacity_requested']},{params['bid_price']},{params['ts_period']},"
            f"{params['ts_window']},{params['ts_subclass']}\r\n"
        )

        print(header + column_headers + data_row)

        return header + column_headers + data_row

class RedirectTSRBuilder:
    def build_tsr(self, params: Dict) -> str:
        """Build TSR string with redirect parameters."""

        print(f"Parameters being sent to TSR builder: {params}")   

        # Convert customer name to code if name is provided
        customer_code = get_customer_code(params['customer_name'])
        
        print(f"Building redirect TSR for provider: {params['provider']}, path: {params.get('path', 'N/A')}")

        # Check if selected_aref is present - needed for redirect
        if 'selected_aref' not in params:
            raise ValueError("'selected_aref' is required for redirect requests")
        
        print(f"Using selected_aref: {params['selected_aref']} for redirect")

        header = (
            f"VERSION=3.3\r\n"
            f"TEMPLATE=transrequest\r\n"
            f"OUTPUT_FORMAT=DATA\r\n"
            f"PRIMARY_PROVIDER_CODE={params['provider']}\r\n"
            f"PRIMARY_PROVIDER_DUNS={PROVIDER_DUNS.get(params['provider'], '')}\r\n"
            f"RETURN_TZ=UT\r\n"
            f"DATA_ROWS=1\r\n"
        )
        
        # Add the redirect-specific columns as per documentation
        column_headers = (
            "COLUMN_HEADERS=CONTINUATION_FLAG,SELLER_CODE,SELLER_DUNS,CUSTOMER_CODE,"
            "CUSTOMER_DUNS,PATH_NAME,SOURCE,SINK,POINT_OF_RECEIPT,POINT_OF_DELIVERY,"
            "START_TIME,STOP_TIME,SERVICE_INCREMENT,TS_CLASS,TS_TYPE,PRECONFIRMED,"
            "CAPACITY_REQUESTED,BID_PRICE,TS_PERIOD,TS_WINDOW,TS_SUBCLASS,"
            "REQUEST_TYPE,RELATED_REF\r\n"
        )
        
        # Include the REQUEST_TYPE=REDIRECT and RELATED_REF=ASSIGNMENT_REF
        data_row = (
            f"N,{params['provider']},{PROVIDER_DUNS.get(params['provider'], '')},"
            f"{customer_code},{CUSTOMER_DUNS[customer_code]},{params['path']},"
            f"{params.get('source', '')},{params.get('sink', '')},"
            f"{params['point_of_receipt']},{params['point_of_delivery']},"
            f"{params['start_time']},{params['stop_time']},{params['service_increment']},"
            f"{params['ts_class']},{params['ts_type']},{params['preconfirmed']},"
            f"{params['capacity_requested']},{params['bid_price']},{params['ts_period']},"
            f"{params['ts_window']},{params['ts_subclass']},"
            f"REDIRECT,{params['selected_aref']}\r\n"
        )

        print(header + column_headers + data_row)

        return header + column_headers + data_row

def get_tsr_builder(params: Dict):
    """Factory function to return appropriate TSR builder based on parameters."""
    if 'redirect' in params and params['redirect']:
        print("Using RedirectTSRBuilder for request")
        return RedirectTSRBuilder()
    print("Using BasicTSRBuilder for request")
    return BasicTSRBuilder()
