# remove_lines.py

def remove_offerings(dict_list, dicts_to_match):
    """
    Remove individual offerings from list of all offerings

    Parameters:
    - dict_list: All offerings
    - dicts_to_match: list of offerings to remove

    Returns:
    - Filtered list with matching dictionaries removed
    """
    # Define the keys to exclude from matching - don't need to match on everything
    exclude_keys = ['capacity', 'cost', 'notes']

    # Convert single dictionary to list for uniform processing
    if isinstance(dicts_to_match, dict):
        dicts_to_match = [dicts_to_match]
    
    # Normalize dicts_to_match - convert null values to empty strings
    normalized_dicts_to_match = []
    for match_dict in dicts_to_match:
        normalized_dict = {}
        for key, value in match_dict.items():
            # Convert None to empty string for consistency
            if value is None:
                normalized_dict[key] = ""
            else:
                normalized_dict[key] = value
        normalized_dicts_to_match.append(normalized_dict)
    
    # Create a filtered list
    filtered_list = []

    for d in dict_list:
        # For each dictionary in our original list, check against all match patterns
        should_keep = True

        for match_dict in normalized_dicts_to_match:
            # Get the keys to match on for this specific match_dict
            match_keys = [key for key in match_dict.keys() if key not in exclude_keys]

            # Check if all match keys have the same values (comparing with None converted to "")
            match_all = True
            for key in match_keys:
                d_value = d.get(key)
                # Convert None to empty string for comparison
                if d_value is None:
                    d_value = ""
                if d_value != match_dict.get(key):
                    match_all = False
                    break
            
            if match_all:
                should_keep = False
                break

        if should_keep:
            filtered_list.append(d)

    return filtered_list