# rule_7f.py

import logging
from typing import List, Dict, Set

class Rule7FProcessor:
    """
    Processor for implementing the 7-F rule for transmission line cost modification.
    
    The rule states that if we own a 7-F line (nerc_priority=7, ts_class='FIRM', ts_type='POINT_TO_POINT')
    for a provider, then:
    - For PNM and DGT providers: Only 2-NH lines (nerc_priority=2, ts_class='NON-FIRM', 
      ts_type='POINT_TO_POINT', increment='HOURLY') can be redirected and made free
    - For all other providers: 1-NS lines (nerc_priority=1, ts_class='NON-FIRM', ts_type='SECONDARY') 
      can be redirected and made free if 7F capacity exists
    - All 1-NS lines that cannot be redirected are removed
    - All 1-NS lines for PNM and DGT are removed regardless of 7F capacity
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        # Providers with special rules
        self.SPECIAL_PROVIDERS = {'PNM', 'DGT'}
        
    def _identify_7f_providers(self, position_lines: List[Dict]) -> Dict[str, List[Dict]]:
        """
        Identify providers with 7F lines and their available capacities.
        
        Returns:
            Dict mapping provider codes to lists of their 7F positions, sorted by capacity
        """
        providers_with_7f = {}
        
        for line in position_lines:
            if (line.get('nerc_priority') == 7 and
                line.get('ts_class') == 'FIRM' and
                line.get('ts_type') == 'POINT_TO_POINT'):
                
                provider = line['provider']
                position_info = {
                    'aref': line['aref'],
                    'capacity': line['capacity'],
                    'source': line['source'],
                    'sink': line['sink']
                }
                
                if provider in providers_with_7f:
                    providers_with_7f[provider].append(position_info)
                else:
                    providers_with_7f[provider] = [position_info]
        
        # Sort positions by capacity in descending order for each provider
        for provider in providers_with_7f:
            providers_with_7f[provider].sort(key=lambda x: x['capacity'], reverse=True)
        
        return providers_with_7f
        
    def _is_1ns_line(self, line: Dict) -> bool:
        """Check if a line matches 1-NS criteria."""
        return (line.get('nerc_priority') == 1 and
                line.get('ts_class') in ['NON-FIRM', 'SECONDARY'] and
                line.get('ts_type') == 'POINT_TO_POINT')
                
    def _is_2nh_line(self, line: Dict) -> bool:
        """Check if a line matches 2-NH criteria."""
        return (line.get('nerc_priority') == 2 and
                line.get('ts_class') == 'NON-FIRM' and
                line.get('ts_type') == 'POINT_TO_POINT' and
                line.get('increment') == 'HOURLY')
    
    def apply_rule(self, position_lines: List[Dict], market_lines: List[Dict]) -> List[Dict]:
        """
        Apply the 7F rule with capacity tracking and position reference.
        Removes all 1-NS lines unless they can be redirected from 7F positions,
        except for special providers where 1-NS lines are always removed.
        """
        try:
            # Get providers with 7F lines and their capacities
            providers_with_7f = self._identify_7f_providers(position_lines)
            modified_lines = []
            
            for line in market_lines:
                provider = line.get('provider')
                
                # Handle 1-NS lines
                if self._is_1ns_line(line):
                    if provider not in self.SPECIAL_PROVIDERS and provider in providers_with_7f:
                        # Only process 1-NS for non-special providers with 7F positions
                        positions = providers_with_7f[provider]
                        total_position_capacity = sum(pos['capacity'] for pos in positions)
                        effective_capacity = min(line['capacity'], total_position_capacity)
                        
                        line['cost'] = 0
                        line['7f_positions'] = positions
                        line['notes'] = f'7F Rule applied: {effective_capacity}MW capacity from positions'
                        line['capacity'] = effective_capacity
                        modified_lines.append(line)
                    # Skip all other 1-NS lines (don't add to modified_lines)
                    
                # Handle special provider 2NH lines
                elif provider in self.SPECIAL_PROVIDERS and self._is_2nh_line(line):
                    positions = providers_with_7f.get(provider, [])
                    if positions:  # Only modify if provider has 7F positions
                        total_position_capacity = sum(pos['capacity'] for pos in positions)
                        effective_capacity = min(line['capacity'], total_position_capacity)
                        
                        line['cost'] = 0
                        line['7f_positions'] = positions
                        line['notes'] = f'7F Rule applied: {effective_capacity}MW capacity from positions'
                        line['capacity'] = effective_capacity
                    modified_lines.append(line)
                    
                else:
                    # Keep all non-1NS, non-2NH lines
                    modified_lines.append(line)
            
            return modified_lines
                
        except Exception as e:
            self.logger.error(f"Error applying 7F rule: {str(e)}")
            raise