import logging

def sort_paths_by_trader_priorities(valid_paths):
    """
    Sort paths based on trader's desired priorities:
    1. Total cost of entire path (lowest first)
    2. Number of legs (least number first)
    3. NERC priority (highest average value across legs first)

    Args:
        valid_paths (list): List of path dictionaries from API response.

    Returns:
        list: Sorted list of path dictionaries.
    """
    logging.info(f"Sorting {len(valid_paths)} paths by trader priorities")
    
    def get_sort_key(path_dict):
        # Get path cost
        total_cost = path_dict.get('cost', 0)
        
        # Get path legs
        path_legs = path_dict.get('path', [])
        num_legs = len(path_legs)
        
        # Compute average NERC priority
        total_priority = 0
        for leg in path_legs:
            total_priority += leg.get('nerc_priority', 0)
        
        avg_nerc_priority = total_priority / num_legs if num_legs > 0 else 0
        
        # Return sort key tuple (total_cost, num_legs, -avg_nerc_priority)
        # We use negative avg_nerc_priority because we want highest first
        return (total_cost, num_legs, -avg_nerc_priority)
    
    # Sort paths based on the sort key
    sorted_paths = sorted(valid_paths, key=get_sort_key)
    
    # Log information about the sorting
    if sorted_paths:
        first_path = sorted_paths[0]
        logging.info(f"Paths sorted successfully. Top path cost={first_path.get('cost')}, "
                     f"legs={len(first_path.get('path', []))}")
    
    return sorted_paths