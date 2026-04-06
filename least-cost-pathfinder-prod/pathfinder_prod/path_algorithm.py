# path_algorithm.py

import sys
import itertools
import logging
import copy

class PathFindingAlgorithm:
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def validate_nodes(self, graph, source, sink):
        """
        Validate that source and sink nodes exist in the graph.
        Uses standardized names for validation.
        
        Args:
            graph (list): List of dicts containing path information
            source (str): Starting node (standardized)
            sink (str): End node (standardized)
            
        Raises:
            ValueError: If source or sink nodes are not found in the graph
        """
        nodes = set([edge['standardized_source'] for edge in graph] + 
                    [edge['standardized_sink'] for edge in graph])
        missing_nodes = []
        
        if source not in nodes:
            missing_nodes.append(f"source node '{source}'")
        if sink not in nodes:
            missing_nodes.append(f"sink node '{sink}'")
            
        if missing_nodes:
            missing_str = " and ".join(missing_nodes)
            raise ValueError(
                f"Unable to find path: {missing_str} not found in available transmission lines. "
                "This typically means there is no available capacity at these points during "
                "the specified time frame. Please verify the capacity requirements and time "
                "period for your request."
            )

    def dijkstra_algorithm_for_multiple_path_return(
        self, 
        graph, 
        source, 
        sink, 
        desired_paths=4,
        max_path_length=None,
        max_attempts=None
    ):
        """
        Find multiple paths from source to sink using Dijkstra's algorithm.
        Uses standardized names for path finding.
        
        Args:
            graph (list): List of dicts containing path information
            source (str): Starting node (standardized)
            sink (str): End node (standardized)
            desired_paths (int): Number of paths to find (default: 4)
            max_path_length (int, optional): Maximum number of edges allowed in a path
            max_attempts (int, optional): Maximum number of attempts to find new paths
                                       (defaults to 2 * desired_paths)
            
        Returns:
            list: List of dictionaries containing paths and their costs
        """
        # Validate inputs
        if max_path_length is not None and max_path_length <= 0:
            raise ValueError("max_path_length must be positive if specified")
        if desired_paths <= 0:
            raise ValueError("desired_paths must be positive")
        if max_attempts is not None and max_attempts <= 0:
            raise ValueError("max_attempts must be positive")
        if not graph:
            raise ValueError("Empty graph provided. No transmission lines available.")

        # Validate source and sink nodes exist in the graph
        self.validate_nodes(graph, source, sink)

        # Set default max_attempts if not specified
        if max_attempts is None:
            max_attempts = 2 * desired_paths

        def dijkstra_algorithm(graph, source, sink, ignoredConnection1=None):
            # Create edges and nodes using standardized names
            nodes = list(set([edge['standardized_source'] for edge in graph] + 
                           [edge['standardized_sink'] for edge in graph]))
            nodes.sort()
            edges = sorted(graph, key=lambda x: x['standardized_source'])
            edges = {key: list(value) for key, value in itertools.groupby(edges, lambda x: x['standardized_source'])}
            edges.update({node: list() for node in list(set(nodes)-set(edges.keys()))})

            # Initialize algorithm variables
            unvisited_nodes = nodes
            paths = {}
            max_value = sys.maxsize

            # Set initial values
            for node in unvisited_nodes:
                paths[node] = {'cost': max_value, 'path': []}
            paths[source]['cost'] = 0

            while unvisited_nodes:
                current_node = None
                for node_i in unvisited_nodes:
                    if current_node == None:
                        current_node = node_i
                    elif paths[node_i]['cost'] < paths[current_node]['cost']:
                        current_node = node_i

                # Update neighbors
                for edge_i in edges[current_node]:
                    neighbor = edge_i['standardized_sink']  # Use standardized sink
                    if edge_i['cost'] != None:
                        tentative_cost = paths[current_node]['cost'] + edge_i['cost']
                        tentative_path = paths[current_node]['path'] + [edge_i]

                        # Check if adding this edge would exceed max_path_length
                        if max_path_length and len(tentative_path) > max_path_length:
                            continue

                        if ignoredConnection1 != None and edge_i['name'] in ignoredConnection1:
                            continue
                        elif tentative_cost < paths[neighbor]['cost']:
                            paths[neighbor]['cost'] = tentative_cost
                            paths[neighbor]['path'] = tentative_path

                unvisited_nodes.remove(current_node)

            return None if paths[sink]['cost'] == max_value else paths[sink]

        def find_multiple_paths(depthLevel, listOfPathsList, pathsToIgnore, x=0):
            checkWithTheseIgnored = pathsToIgnore
            shortest = []

            try:
                for pathList in listOfPathsList:
                    if not pathList or 'path' not in pathList:
                        continue

                    for path in pathList['path']:
                        checkWithTheseIgnored.append(path['name'])
                        tempPathList = copy.copy(listOfPathsList)
                        tempPathList.pop(0)

                        try:
                            temp = find_multiple_paths(depthLevel, tempPathList, copy.copy(checkWithTheseIgnored), x+1)
                            if shortest == [] or (temp and temp['cost'] < shortest['cost']):
                                shortest = temp
                        except RecursionError:
                            self.logger.warning(f"Recursion depth exceeded at level {x}")
                            continue
                        except Exception as e:
                            self.logger.warning(f"Error finding path at level {x}: {str(e)}")
                            continue

            except Exception as e:
                self.logger.warning(f"Error in find_multiple_paths: {str(e)}")
                return None

            if x <= depthLevel:
                return shortest
            return dijkstra_algorithm(graph, source, sink, pathsToIgnore)

        # Get initial shortest path
        output = [dijkstra_algorithm(graph, source, sink)]
        if not output[0]:
            self.logger.error(f"No initial path found from {source} to {sink}")
            return []

        # Find alternative paths with multiple attempts
        attempts = 0
        depth = 0

        while len(output) < desired_paths and attempts < max_attempts:
            next_path = find_multiple_paths(depth, output, [])

            if next_path:
                # Check if this path is significantly different from existing paths
                # and doesn't exceed max_path_length
                is_unique = True
                for existing_path in output:
                    if set(edge['name'] for edge in next_path['path']) == set(edge['name'] for edge in existing_path['path']):
                        is_unique = False
                        break

                if is_unique and (max_path_length is None or len(next_path['path']) <= max_path_length):
                    output.append(next_path)
                    depth += 1  # Increase depth only when we find a valid path

            attempts += 1

            # If we're not finding paths at current depth, increase it
            if attempts % 3 == 0:
                depth += 1
                self.logger.info(f"Increasing search depth to {depth}")

        if len(output) < desired_paths:
            self.logger.warning(f"Could only find {len(output)} paths out of {desired_paths} desired paths after {attempts} attempts")

        return output