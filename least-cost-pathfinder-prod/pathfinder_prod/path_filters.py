# path_filters.py

from typing import List, Dict
import logging

class PathFilter:
    """Class for filtering invalid transmission paths based on various rules."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def is_6nn_line(self, line: dict) -> bool:
        """
        Check if a transmission line is a 6-NN line.
        
        A 6-NN line must have:
        - nerc_priority = 6
        - ts_class = "NON-FIRM"
        - ts_type = "NETWORK"
        
        Args:
            line (dict): Dictionary containing line information
            
        Returns:
            bool: True if the line is a 6-NN line, False otherwise
        """
        return (
            line.get('nerc_priority') == 6 and
            line.get('ts_class') == "NON-FIRM" and
            line.get('ts_type') == "NETWORK"
        )

    def filter_invalid_paths(self, paths: List[dict]) -> List[dict]:
        """
        Filter out invalid paths based on 6-NN line rules.
        
        A path is invalid if it contains two or more 6-NN lines from different providers.
        
        Args:
            paths (List[dict]): List of paths to filter. Each path should be a dictionary
                              containing 'path' key with a list of line dictionaries.
            
        Returns:
            List[dict]: List of valid paths
        """
        valid_paths = []
        
        for path in paths:
            # Find all 6-NN lines in the path
            six_nn_lines = [
                line for line in path['path']
                if self.is_6nn_line(line)
            ]
            
            # If less than 2 6-NN lines, path is valid
            if len(six_nn_lines) < 2:
                valid_paths.append(path)
                continue
            
            # Get unique providers of 6-NN lines
            providers = {line['provider'] for line in six_nn_lines}
            
            # If all 6-NN lines are from the same provider, path is valid
            if len(providers) == 1:
                valid_paths.append(path)
                continue
                
            self.logger.debug(
                f"Filtered out path with 6-NN lines from multiple providers: {providers}"
            )
        
        self.logger.info(
            f"Filtered {len(paths) - len(valid_paths)} invalid paths. "
            f"{len(valid_paths)} valid paths remaining."
        )
        
        return valid_paths