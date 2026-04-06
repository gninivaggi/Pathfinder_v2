# yen_algorithm.py

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Set, Optional, Tuple
import heapq
import time

@dataclass(order=True)
class PrioritizedItem:
    priority: float
    node: str = field(compare=False)
    path: List[dict] = field(compare=False)

class YenAlgorithm:
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        self.execution_time = 0

    def validate_nodes(self, graph: List[dict], standardized_source: str, standardized_sink: str) -> None:
        """
        Validate that standardized_source and standardized_sink nodes exist in the graph.
        """
        nodes = set([edge['standardized_source'] for edge in graph] + [edge['standardized_sink'] for edge in graph])
        missing_nodes = []
        
        if standardized_source not in nodes:
            missing_nodes.append(f"standardized_source node '{standardized_source}'")
        if standardized_sink not in nodes:
            missing_nodes.append(f"standardized_sink node '{standardized_sink}'")
            
        if missing_nodes:
            missing_str = " and ".join(missing_nodes)
            raise ValueError(
                f"Unable to find path: {missing_str} not found in available transmission lines. "
                "This typically means there is no available capacity at these points during "
                "the specified time frame. Please verify the capacity requirements and time "
                "period for your request."
            )

    def dijkstra_algorithm(
        self, 
        graph: List[dict], 
        standardized_source: str, 
        standardized_sink: str, 
        ignored_edges: Optional[Set[str]] = None,
        max_path_length: Optional[int] = None
    ) -> Optional[dict]:
        """
        Implementation of Dijkstra's algorithm using a priority queue
        """
        nodes = set([edge['standardized_source'] for edge in graph] + [edge['standardized_sink'] for edge in graph])
        edges = {}
        for edge in graph:
            if edge['standardized_source'] not in edges:
                edges[edge['standardized_source']] = []
            edges[edge['standardized_source']].append(edge)

        distances = {node: float('infinity') for node in nodes}
        distances[standardized_source] = 0
        
        pq = []
        heapq.heappush(pq, PrioritizedItem(0, standardized_source, []))
        
        best_paths = {node: [] for node in nodes}
        
        while pq:
            current = heapq.heappop(pq)
            current_node = current.node
            current_distance = current.priority
            current_path = current.path
            
            if current_distance > distances[current_node]:
                continue
                
            for edge in edges.get(current_node, []):
                if ignored_edges and edge['name'] in ignored_edges:
                    continue
                    
                neighbor = edge['standardized_sink']
                if edge['cost'] is not None:
                    distance = current_distance + edge['cost']
                    new_path = current_path + [edge]
                    
                    if max_path_length and len(new_path) > max_path_length:
                        continue
                        
                    if distance < distances[neighbor]:
                        distances[neighbor] = distance
                        best_paths[neighbor] = new_path
                        heapq.heappush(pq, PrioritizedItem(distance, neighbor, new_path))
        
        if distances[standardized_sink] == float('infinity'):
            return None
            
        return {
            'cost': distances[standardized_sink],
            'path': best_paths[standardized_sink]
        }

    def find_k_shortest_paths(
        self,
        graph: List[dict],
        standardized_source: str,
        standardized_sink: str,
        desired_paths: int = 4,
        max_path_length: Optional[int] = None,
        max_attempts: Optional[int] = None
    ) -> Tuple[List[dict], float]:
        """
        Find k shortest paths using Yen's algorithm
        """
        start_time = time.perf_counter()

        # Validate inputs
        if not graph:
            raise ValueError("Empty graph provided. No transmission lines available.")
        if desired_paths <= 0:
            raise ValueError("desired_paths must be positive")
        if max_path_length is not None and max_path_length <= 0:
            raise ValueError("max_path_length must be positive if specified")

        # Validate standardized_source and standardized_sink nodes exist in the graph
        self.validate_nodes(graph, standardized_source, standardized_sink)

        # If only one path is desired, just run Dijkstra's
        if desired_paths == 1:
            result = self.dijkstra_algorithm(graph, standardized_source, standardized_sink, max_path_length=max_path_length)
            if not result:
                return [], time.perf_counter() - start_time
            return [result], time.perf_counter() - start_time

        # Set default max_attempts if not specified
        if max_attempts is None:
            max_attempts = 2 * desired_paths

        # Initialize algorithm structures
        A = []  # List of shortest paths found
        B = []  # Candidate paths priority queue
        attempts = 0

        # Find the first shortest path
        first_path = self.dijkstra_algorithm(graph, standardized_source, standardized_sink, max_path_length=max_path_length)
        if not first_path:
            self.logger.error(f"No initial path found from {standardized_source} to {standardized_sink}")
            return [], time.perf_counter() - start_time

        A.append(first_path)

        # Find k-1 more shortest paths
        while len(A) < desired_paths and attempts < max_attempts:
            prev_path = A[-1]
            
            # Get nodes from the previous path
            path_nodes = [edge['standardized_source'] for edge in prev_path['path']]
            if prev_path['path']:
                path_nodes.append(prev_path['path'][-1]['standardized_sink'])

            # Try to find new candidates through each node
            for i in range(len(path_nodes) - 1):
                spur_node = path_nodes[i]
                root_path = prev_path['path'][:i]
                root_cost = sum(edge['cost'] for edge in root_path)

                # Collect edges to ignore
                ignored_edges = set()
                
                # Ignore edges in the root path
                ignored_edges.update(edge['name'] for edge in root_path)
                
                # Ignore edges that have been used in the same position in previous paths
                for path in A:
                    if len(path['path']) > i and all(
                        a['name'] == b['name'] for a, b in zip(path['path'][:i], root_path)
                    ):
                        if len(path['path']) > i:
                            ignored_edges.add(path['path'][i]['name'])

                # Find spur path
                spur_result = self.dijkstra_algorithm(
                    graph,
                    spur_node,
                    standardized_sink,
                    ignored_edges,
                    max_path_length=max_path_length if max_path_length is None else max_path_length - len(root_path)
                )

                if spur_result:
                    # Complete path = root_path + spur_path
                    total_path = {
                        'path': root_path + spur_result['path'],
                        'cost': root_cost + spur_result['cost']
                    }

                    # Check if this path is unique
                    is_unique = True
                    for existing_path in A + [item.path for item in B]:
                        if self._paths_are_equal(total_path['path'], existing_path['path']):
                            is_unique = False
                            break

                    if is_unique:
                        heapq.heappush(B, PrioritizedItem(total_path['cost'], '', total_path))

            # Add the best candidate to A
            while B and len(A) < desired_paths:
                next_path = heapq.heappop(B).path
                if max_path_length is None or len(next_path['path']) <= max_path_length:
                    A.append(next_path)

            attempts += 1

        if len(A) < desired_paths:
            self.logger.warning(
                f"Could only find {len(A)} paths out of {desired_paths} desired paths "
                f"after {attempts} attempts"
            )

        execution_time = time.perf_counter() - start_time
        return A, execution_time

    def _paths_are_equal(self, path1: List[dict], path2: List[dict]) -> bool:
        """Helper to check if two paths use the same edges"""
        return set(edge['name'] for edge in path1) == set(edge['name'] for edge in path2)