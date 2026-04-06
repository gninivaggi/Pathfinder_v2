# network_rule_processor.py

import logging
from typing import List, Dict, Set, Tuple

class NetworkRuleProcessor:
    """
    Processes transmission paths to enforce the rule that network/network_modification lines
    can only be used if the final sink has the same provider.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
    def identify_sink_providers(self, paths: List[dict], target_sink: str) -> Set[str]:
        """
        Identifies all providers that can serve as the final sink for the target.
        
        Args:
            paths (List[dict]): List of all possible transmission paths
            target_sink (str): The target sink location (standardized)
            
        Returns:
            Set[str]: Set of provider codes that can serve the target sink
        """
        providers = set()
        for path in paths:
            if path.get('standardized_sink') == target_sink:
                providers.add(path.get('provider'))
        
        self.logger.info(f"Identified {len(providers)} possible providers for sink {target_sink}: {providers}")
        return providers
        
    def preprocess_network_lines(self, paths: List[dict], target_sink: str) -> Tuple[List[dict], List[dict]]:
        """
        Filters out network/network_modification lines from providers that cannot be the final sink.
        
        Args:
            paths (List[dict]): List of all possible transmission paths
            target_sink (str): The target sink location (standardized)
            
        Returns:
            Tuple[List[dict], List[dict]]: (Filtered paths, Removed paths)
        """
        # Identify valid providers for the target sink
        valid_providers = self.identify_sink_providers(paths, target_sink)
        
        if not valid_providers:
            self.logger.warning(f"No providers found for sink {target_sink}. Cannot apply network rule.")
            return paths, []
            
        # Filter out invalid network lines
        filtered_paths = []
        removed_paths = []
        
        for path in paths:
            ts_type = path.get('ts_type', '').upper()
            if ts_type in ['NETWORK', 'NETWORK_MODIFICATION'] and path.get('provider') not in valid_providers:
                removed_paths.append(path)
            else:
                filtered_paths.append(path)
            
        self.logger.info(f"Pre-processing: Removed {len(removed_paths)} network lines from providers that cannot be the final sink")
        return filtered_paths, removed_paths
        
    def postprocess_paths(self, path_results: List[dict]) -> Tuple[List[dict], List[dict]]:
        """
        Validates paths to ensure that any network/network_modification lines have providers
        that match the provider of the final sink in that path.
        
        Args:
            path_results (List[dict]): List of path results from pathfinding algorithm
            
        Returns:
            Tuple[List[dict], List[dict]]: (Valid paths, Invalid paths)
        """
        valid_paths = []
        invalid_paths = []
        
        for path_result in path_results:
            path_edges = path_result.get('path', [])
            if not path_edges:
                valid_paths.append(path_result)  # Empty paths are considered valid
                continue
                
            # Determine the provider of the final edge (sink)
            final_edge_provider = path_edges[-1].get('provider') if path_edges else None
            
            # Check if any network line has a different provider
            is_valid = True
            for edge in path_edges:
                # ts_type = edge.get('ts_type', '').upper()
                ts_type = edge.get('ts_type', '')
                if ts_type in ['NETWORK', 'NETWORK_MODIFICATION'] and edge.get('provider') != final_edge_provider:
                    is_valid = False
                    self.logger.debug(f"Invalid path: Network line from provider {edge.get('provider')} but final sink provider is {final_edge_provider}")
                    break
                    
            if is_valid:
                valid_paths.append(path_result)
            else:
                invalid_paths.append(path_result)
                
        self.logger.info(f"Post-processing: {len(valid_paths)} valid paths, {len(invalid_paths)} invalid paths")
        return valid_paths, invalid_paths