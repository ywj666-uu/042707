import os
import json
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from collections import defaultdict
import pickle
from datetime import datetime

from django.conf import settings
from ..models import BayesianNetwork, DecisionScenario


@dataclass
class BayesianNode:
    name: str
    variable_type: str = 'categorical'
    states: List[str] = field(default_factory=list)
    parents: List[str] = field(default_factory=list)
    cpd: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'variable_type': self.variable_type,
            'states': self.states,
            'parents': self.parents,
            'cpd': self.cpd
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BayesianNode':
        return cls(
            name=data['name'],
            variable_type=data.get('variable_type', 'categorical'),
            states=data.get('states', []),
            parents=data.get('parents', []),
            cpd=data.get('cpd', {})
        )


class BayesianNetworkEngine:
    def __init__(self):
        self.nodes: Dict[str, BayesianNode] = {}
        self.edges: List[Tuple[str, str]] = []
        self._topological_order: Optional[List[str]] = None
    
    def add_node(self, node: BayesianNode) -> None:
        self.nodes[node.name] = node
        self._topological_order = None
    
    def add_edge(self, parent: str, child: str) -> None:
        if parent not in self.nodes or child not in self.nodes:
            raise ValueError(f"Node not found: {parent} or {child}")
        
        if child not in self.nodes[parent].parents:
            self.nodes[child].parents.append(parent)
        
        edge = (parent, child)
        if edge not in self.edges:
            self.edges.append(edge)
        
        self._topological_order = None
    
    def _get_topological_order(self) -> List[str]:
        if self._topological_order is not None:
            return self._topological_order
        
        in_degree = {node: 0 for node in self.nodes}
        for parent, child in self.edges:
            in_degree[child] += 1
        
        queue = [node for node, degree in in_degree.items() if degree == 0]
        result = []
        
        while queue:
            node = queue.pop(0)
            result.append(node)
            
            for parent, child in self.edges:
                if parent == node:
                    in_degree[child] -= 1
                    if in_degree[child] == 0:
                        queue.append(child)
        
        if len(result) != len(self.nodes):
            raise ValueError("Graph contains a cycle")
        
        self._topological_order = result
        return result
    
    def set_cpd(self, node_name: str, cpd: Dict[str, float]) -> None:
        if node_name not in self.nodes:
            raise ValueError(f"Node not found: {node_name}")
        self.nodes[node_name].cpd = cpd
    
    def _get_cpd_key(self, node_name: str, evidence: Dict[str, str]) -> str:
        node = self.nodes[node_name]
        if not node.parents:
            return node_name
        
        parent_values = []
        for parent in node.parents:
            if parent in evidence:
                parent_values.append(f"{parent}={evidence[parent]}")
            else:
                raise ValueError(f"Missing evidence for parent {parent}")
        
        return f"{node_name}|{','.join(parent_values)}"
    
    def get_probability(self, node_name: str, state: str, evidence: Dict[str, str] = None) -> float:
        if node_name not in self.nodes:
            raise ValueError(f"Node not found: {node_name}")
        
        node = self.nodes[node_name]
        if state not in node.states:
            raise ValueError(f"State {state} not found in node {node_name}")
        
        evidence = evidence or {}
        
        if not node.parents:
            cpd_key = node_name
            return node.cpd.get(cpd_key, {}).get(state, 1.0 / len(node.states))
        
        cpd_key = self._get_cpd_key(node_name, evidence)
        state_probs = node.cpd.get(cpd_key, {})
        
        if state in state_probs:
            return state_probs[state]
        
        total = sum(state_probs.values())
        if total > 0:
            return 1.0 / len(node.states)
        
        return 1.0 / len(node.states)
    
    def inference(self, query: Dict[str, str], evidence: Dict[str, str] = None) -> Dict[str, float]:
        evidence = evidence or {}
        
        nodes_to_consider = set()
        for node_name in query:
            nodes_to_consider.add(node_name)
            stack = [node_name]
            while stack:
                current = stack.pop()
                for parent in self.nodes[current].parents:
                    if parent not in nodes_to_consider:
                        nodes_to_consider.add(parent)
                        stack.append(parent)
        
        topo_order = [n for n in self._get_topological_order() if n in nodes_to_consider]
        
        joint_prob = 1.0
        for node_name in topo_order:
            if node_name in evidence:
                prob = self.get_probability(node_name, evidence[node_name], evidence)
                joint_prob *= prob
            elif node_name in query:
                prob = self.get_probability(node_name, query[node_name], evidence)
                joint_prob *= prob
        
        return {'probability': joint_prob, 'query': query, 'evidence': evidence}
    
    def predict(self, target_node: str, evidence: Dict[str, str] = None) -> Dict[str, Any]:
        if target_node not in self.nodes:
            raise ValueError(f"Target node not found: {target_node}")
        
        node = self.nodes[target_node]
        evidence = evidence or {}
        
        probabilities = {}
        for state in node.states:
            query = {target_node: state}
            result = self.inference(query, evidence)
            probabilities[state] = result['probability']
        
        total = sum(probabilities.values())
        if total > 0:
            probabilities = {k: v / total for k, v in probabilities.items()}
        
        sorted_probs = sorted(probabilities.items(), key=lambda x: x[1], reverse=True)
        predicted_state = sorted_probs[0][0] if sorted_probs else None
        
        return {
            'predicted_state': predicted_state,
            'probabilities': probabilities,
            'confidence': sorted_probs[0][1] if sorted_probs else 0.0,
            'evidence': evidence
        }
    
    def learn_parameters(self, data: List[Dict[str, Any]], smoothing: float = 1.0) -> None:
        if not data:
            return
        
        node_values = defaultdict(lambda: defaultdict(int))
        parent_combos = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
        
        for row in data:
            for node_name, node in self.nodes.items():
                if node_name in row:
                    value = str(row[node_name])
                    node_values[node_name][value] += 1
                    
                    parent_values = {}
                    for parent in node.parents:
                        if parent in row:
                            parent_values[parent] = str(row[parent])
                    
                    if parent_values:
                        combo_key = ','.join([f"{k}={v}" for k, v in sorted(parent_values.items())])
                        parent_combos[node_name][combo_key][value] += 1
        
        for node_name, node in self.nodes.items():
            if not node.parents:
                total = sum(node_values[node_name].values())
                if total > 0:
                    cpd = {}
                    for state in node.states:
                        count = node_values[node_name].get(state, 0)
                        cpd[state] = (count + smoothing) / (total + smoothing * len(node.states))
                    node.cpd = {node_name: cpd}
            else:
                node.cpd = {}
                for combo_key, value_counts in parent_combos[node_name].items():
                    total = sum(value_counts.values())
                    if total > 0:
                        cpd = {}
                        for state in node.states:
                            count = value_counts.get(state, 0)
                            cpd[state] = (count + smoothing) / (total + smoothing * len(node.states))
                        node.cpd[f"{node_name}|{combo_key}"] = cpd
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'nodes': {name: node.to_dict() for name, node in self.nodes.items()},
            'edges': self.edges
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BayesianNetworkEngine':
        engine = cls()
        for node_name, node_data in data.get('nodes', {}).items():
            engine.add_node(BayesianNode.from_dict(node_data))
        for parent, child in data.get('edges', []):
            engine.add_edge(parent, child)
        return engine
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            pickle.dump(self.to_dict(), f)
    
    @classmethod
    def load(cls, path: str) -> 'BayesianNetworkEngine':
        with open(path, 'rb') as f:
            data = pickle.load(f)
        return cls.from_dict(data)


class ChurnPredictionBayesianNetwork:
    def __init__(self):
        self.engine = BayesianNetworkEngine()
        self._initialize_network()
    
    def _initialize_network(self) -> None:
        self.engine.add_node(BayesianNode(
            name='contract_days_remaining',
            states=['very_close', 'close', 'medium', 'far']
        ))
        
        self.engine.add_node(BayesianNode(
            name='days_since_last_booking',
            states=['recent', 'moderate', 'long', 'very_long']
        ))
        
        self.engine.add_node(BayesianNode(
            name='booking_trend',
            states=['increasing', 'stable', 'declining', 'sharp_declining']
        ))
        
        self.engine.add_node(BayesianNode(
            name='customer_rating',
            states=['low', 'medium', 'high', 'excellent']
        ))
        
        self.engine.add_node(BayesianNode(
            name='auto_renewal',
            states=['yes', 'no']
        ))
        
        self.engine.add_node(BayesianNode(
            name='churn_risk',
            states=['low', 'medium', 'high', 'critical']
        ))
        
        self.engine.add_edge('contract_days_remaining', 'churn_risk')
        self.engine.add_edge('days_since_last_booking', 'churn_risk')
        self.engine.add_edge('booking_trend', 'churn_risk')
        self.engine.add_edge('customer_rating', 'churn_risk')
        self.engine.add_edge('auto_renewal', 'churn_risk')
        
        self._set_default_cpds()
    
    def _set_default_cpds(self) -> None:
        self.engine.set_cpd('contract_days_remaining', {
            'contract_days_remaining': {
                'very_close': 0.15,
                'close': 0.20,
                'medium': 0.35,
                'far': 0.30
            }
        })
        
        self.engine.set_cpd('days_since_last_booking', {
            'days_since_last_booking': {
                'recent': 0.30,
                'moderate': 0.30,
                'long': 0.25,
                'very_long': 0.15
            }
        })
        
        self.engine.set_cpd('booking_trend', {
            'booking_trend': {
                'increasing': 0.20,
                'stable': 0.40,
                'declining': 0.25,
                'sharp_declining': 0.15
            }
        })
        
        self.engine.set_cpd('customer_rating', {
            'customer_rating': {
                'low': 0.10,
                'medium': 0.30,
                'high': 0.40,
                'excellent': 0.20
            }
        })
        
        self.engine.set_cpd('auto_renewal', {
            'auto_renewal': {
                'yes': 0.60,
                'no': 0.40
            }
        })
        
        churn_cpd = {}
        for contract in ['very_close', 'close', 'medium', 'far']:
            for booking in ['recent', 'moderate', 'long', 'very_long']:
                for trend in ['increasing', 'stable', 'declining', 'sharp_declining']:
                    for rating in ['low', 'medium', 'high', 'excellent']:
                        for auto in ['yes', 'no']:
                            key = f"churn_risk|contract_days_remaining={contract},days_since_last_booking={booking},booking_trend={trend},customer_rating={rating},auto_renewal={auto}"
                            
                            risk_score = 0
                            
                            if contract == 'very_close':
                                risk_score += 30
                            elif contract == 'close':
                                risk_score += 15
                            
                            if booking == 'very_long':
                                risk_score += 25
                            elif booking == 'long':
                                risk_score += 15
                            
                            if trend == 'sharp_declining':
                                risk_score += 25
                            elif trend == 'declining':
                                risk_score += 10
                            
                            if rating == 'low':
                                risk_score += 20
                            elif rating == 'medium':
                                risk_score += 5
                            
                            if auto == 'no':
                                risk_score += 10
                            
                            if risk_score >= 70:
                                churn_cpd[key] = {'critical': 0.70, 'high': 0.20, 'medium': 0.08, 'low': 0.02}
                            elif risk_score >= 50:
                                churn_cpd[key] = {'critical': 0.15, 'high': 0.50, 'medium': 0.25, 'low': 0.10}
                            elif risk_score >= 30:
                                churn_cpd[key] = {'critical': 0.05, 'high': 0.15, 'medium': 0.50, 'low': 0.30}
                            else:
                                churn_cpd[key] = {'critical': 0.01, 'high': 0.04, 'medium': 0.15, 'low': 0.80}
        
        self.engine.nodes['churn_risk'].cpd = churn_cpd
    
    def predict_churn(self, features: Dict[str, Any]) -> Dict[str, Any]:
        evidence = {}
        
        contract_days = features.get('contract_days_remaining', 999)
        if contract_days < 30:
            evidence['contract_days_remaining'] = 'very_close'
        elif contract_days < 60:
            evidence['contract_days_remaining'] = 'close'
        elif contract_days < 90:
            evidence['contract_days_remaining'] = 'medium'
        else:
            evidence['contract_days_remaining'] = 'far'
        
        days_since = features.get('days_since_last_booking', 0)
        if days_since < 7:
            evidence['days_since_last_booking'] = 'recent'
        elif days_since < 30:
            evidence['days_since_last_booking'] = 'moderate'
        elif days_since < 60:
            evidence['days_since_last_booking'] = 'long'
        else:
            evidence['days_since_last_booking'] = 'very_long'
        
        booking_trend = features.get('booking_trend_30d', 0)
        if booking_trend > 0.1:
            evidence['booking_trend'] = 'increasing'
        elif booking_trend > -0.1:
            evidence['booking_trend'] = 'stable'
        elif booking_trend > -0.3:
            evidence['booking_trend'] = 'declining'
        else:
            evidence['booking_trend'] = 'sharp_declining'
        
        rating = features.get('customer_rating', 3)
        if rating <= 2:
            evidence['customer_rating'] = 'low'
        elif rating == 3:
            evidence['customer_rating'] = 'medium'
        elif rating == 4:
            evidence['customer_rating'] = 'high'
        else:
            evidence['customer_rating'] = 'excellent'
        
        auto_renewal = features.get('auto_renewal', 0)
        evidence['auto_renewal'] = 'yes' if auto_renewal else 'no'
        
        result = self.engine.predict('churn_risk', evidence)
        
        probs = result['probabilities']
        churn_probability = (
            probs.get('critical', 0) * 100 +
            probs.get('high', 0) * 75 +
            probs.get('medium', 0) * 40 +
            probs.get('low', 0) * 10
        )
        
        risk_level_map = {
            'critical': 'critical',
            'high': 'high',
            'medium': 'medium',
            'low': 'low'
        }
        
        return {
            'churn_probability': round(churn_probability, 2),
            'risk_level': risk_level_map.get(result['predicted_state'], 'low'),
            'risk_probabilities': {
                'critical': round(probs.get('critical', 0) * 100, 2),
                'high': round(probs.get('high', 0) * 100, 2),
                'medium': round(probs.get('medium', 0) * 100, 2),
                'low': round(probs.get('low', 0) * 100, 2)
            },
            'confidence': round(result['confidence'] * 100, 2),
            'evidence': evidence,
            'engine_type': 'bayesian_network'
        }
    
    def train(self, training_data: List[Dict[str, Any]]) -> None:
        formatted_data = []
        for data in training_data:
            formatted_row = {}
            
            contract_days = data.get('contract_days_remaining', 999)
            if contract_days < 30:
                formatted_row['contract_days_remaining'] = 'very_close'
            elif contract_days < 60:
                formatted_row['contract_days_remaining'] = 'close'
            elif contract_days < 90:
                formatted_row['contract_days_remaining'] = 'medium'
            else:
                formatted_row['contract_days_remaining'] = 'far'
            
            days_since = data.get('days_since_last_booking', 0)
            if days_since < 7:
                formatted_row['days_since_last_booking'] = 'recent'
            elif days_since < 30:
                formatted_row['days_since_last_booking'] = 'moderate'
            elif days_since < 60:
                formatted_row['days_since_last_booking'] = 'long'
            else:
                formatted_row['days_since_last_booking'] = 'very_long'
            
            booking_trend = data.get('booking_trend_30d', 0)
            if booking_trend > 0.1:
                formatted_row['booking_trend'] = 'increasing'
            elif booking_trend > -0.1:
                formatted_row['booking_trend'] = 'stable'
            elif booking_trend > -0.3:
                formatted_row['booking_trend'] = 'declining'
            else:
                formatted_row['booking_trend'] = 'sharp_declining'
            
            rating = data.get('customer_rating', 3)
            if rating <= 2:
                formatted_row['customer_rating'] = 'low'
            elif rating == 3:
                formatted_row['customer_rating'] = 'medium'
            elif rating == 4:
                formatted_row['customer_rating'] = 'high'
            else:
                formatted_row['customer_rating'] = 'excellent'
            
            auto_renewal = data.get('auto_renewal', 0)
            formatted_row['auto_renewal'] = 'yes' if auto_renewal else 'no'
            
            if 'churn_risk' in data:
                formatted_row['churn_risk'] = data['churn_risk']
            
            formatted_data.append(formatted_row)
        
        self.engine.learn_parameters(formatted_data)


churn_bayesian_network = ChurnPredictionBayesianNetwork()
