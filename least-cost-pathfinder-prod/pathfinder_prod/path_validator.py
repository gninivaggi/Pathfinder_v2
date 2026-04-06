# path_validator.py

import logging
from typing import List, Dict, Set, Tuple
from oasis_query import OasisLineQuery

class PathValidator:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.oasis_client = OasisLineQuery()
        
    def _extract_unique_lines(self, paths: List[Dict]) -> List[Dict]:
        """Extract unique transmission lines from paths."""
        unique_lines = {}
        
        for path_info in paths:
            for line in path_info['path']:
                # Create unique key for the line
                line_key = (line['provider'], line['source'], line['sink'])
                if line_key not in unique_lines:
                    unique_lines[line_key] = line
                    
        return list(unique_lines.values())
        
    def validate_paths(self, paths: List[Dict], start_time: str, 
                      stop_time: str, min_capacity: float) -> Tuple[List[Dict], List[Dict]]:
        """
        Validate paths by checking each line's availability in OASIS.
        
        Args:
            paths: List of paths from algorithm
            start_time: Start time in YYYYMMDDHHMMSSUT format
            stop_time: Stop time in YYYYMMDDHHMMSSUT format
            min_capacity: Minimum required capacity
            
        Returns:
            Tuple of (valid_paths, invalid_paths)
        """
        try:
            # Get unique lines
            unique_lines = self._extract_unique_lines(paths)
            
            # Track invalid lines
            invalid_lines = set()
            
            # Check each unique line
            for line in unique_lines:
                has_capacity, _ = self.oasis_client.oasis_request(
                    provider=line['provider'],
                    source=line['source'],
                    sink=line['sink'],
                    service_increment='HOURLY',  # Always check hourly availability
                    start_time=start_time,
                    stop_time=stop_time,
                    min_capacity=min_capacity,
                    min_priority=1  # Use minimum priority as we just need capacity check
                )
                
                if not has_capacity:
                    invalid_lines.add((line['provider'], line['source'], line['sink']))
            
            # Separate valid and invalid paths
            valid_paths = []
            invalid_paths = []
            
            for path_info in paths:
                is_valid = True
                for line in path_info['path']:
                    if (line['provider'], line['source'], line['sink']) in invalid_lines:
                        is_valid = False
                        break
                        
                if is_valid:
                    valid_paths.append(path_info)
                else:
                    invalid_paths.append(path_info)
            
            return valid_paths, invalid_paths
            
        except Exception as e:
            self.logger.error(f"Path validation failed: {str(e)}")
            raise