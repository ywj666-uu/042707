import os
import pickle
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from collections import defaultdict

from .interfaces import (
    IDecisionEngine, IChurnPredictionEngine, 
    DecisionContext, DecisionResult, EngineType
)
from .config import IConfiguration, get_config


class BayesianNode:
    def __init__(self, name: str, states: List[str], parents: List[str] = None):
        self.name = name
        self.states = states
        self.parents = parents or []
        self.cpd: Dict[str, Dict[str, float]] = {}
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'states': self.states,
            'parents': self.parents,
            'cpd': self.cpd
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BayesianNode':
        node = cls(
            name=data['name'],
            states=data['states'],
            parents=data.get('parents', [])
        )
        node.cpd = data.get('cpd', {})
        return node


class BayesianNetworkCore:
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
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
    
    def set_cpd(self, node_name: str, cpd: Dict[str, Dict[str, float]]) -> None:
        if node_name not in self.nodes:
            raise ValueError(f"Node not found: {node_name}")
        self.nodes[node_name].cpd = cpd
    
    def get_probability(self, node_name: str, state: str, evidence: Dict[str, str] = None) -> float:
        if node_name not in self.nodes:
            raise ValueError(f"Node not found: {node_name}")
        
        node = self.nodes[node_name]
        if state not in node.states:
            raise ValueError(f"State {state} not found in node {node_name}")
        
        evidence = evidence or {}
        
        if not node.parents:
            cpd = node.cpd.get(node_name, {})
            return cpd.get(state, 1.0 / len(node.states))
        
        parent_values = []
        for parent in node.parents:
            if parent in evidence:
                parent_values.append(f"{parent}={evidence[parent]}")
        
        cpd_key = f"{node_name}|{','.join(parent_values)}" if parent_values else node_name
        state_probs = node.cpd.get(cpd_key, {})
        
        if state in state_probs:
            return state_probs[state]
        
        total = sum(state_probs.values())
        if total > 0:
            return 1.0 / len(node.states)
        
        return 1.0 / len(node.states)
    
    def predict(self, target_node: str, evidence: Dict[str, str] = None) -> Dict[str, Any]:
        if target_node not in self.nodes:
            raise ValueError(f"Target node not found: {target_node}")
        
        node = self.nodes[target_node]
        evidence = evidence or {}
        
        probabilities = {}
        for state in node.states:
            probabilities[state] = self.get_probability(state, evidence)
        
        total = sum(probabilities.values())
        if total > 0 and total != 1.0:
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
    def from_dict(cls, data: Dict[str, Any], config: IConfiguration = None) -> 'BayesianNetworkCore':
        engine = cls(config)
        for node_name, node_data in data.get('nodes', {}).items():
            engine.add_node(BayesianNode.from_dict(node_data))
        for parent, child in data.get('edges', []):
            engine.add_edge(parent, child)
        return engine


class BayesianChurnEngine(IChurnPredictionEngine):
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
        self._engine = BayesianNetworkCore(self._config)
        self._model_path: Optional[str] = None
        self._initialize_network()
    
    @property
    def engine_type(self) -> EngineType:
        return EngineType.BAYESIAN
    
    @property
    def supported_scenarios(self) -> List[str]:
        return ['churn_prediction', 'risk_assessment']
    
    def can_handle(self, scenario: str) -> bool:
        return scenario in self.supported_scenarios
    
    def _initialize_network(self) -> None:
        node_configs = self._config.get('bayesian_network.nodes', [])
        for node_config in node_configs:
            self._engine.add_node(BayesianNode(
                name=node_config['name'],
                states=node_config['states']
            ))
        
        edges = self._config.get('bayesian_network.edges', [])
        for parent, child in edges:
            self._engine.add_edge(parent, child)
        
        self._set_default_cpds()
    
    def _set_default_cpds(self) -> None:
        self._engine.set_cpd('contract_days_remaining', {
            'contract_days_remaining': {
                'very_close': 0.15,
                'close': 0.20,
                'medium': 0.35,
                'far': 0.30
            }
        })
        
        self._engine.set_cpd('days_since_last_booking', {
            'days_since_last_booking': {
                'recent': 0.30,
                'moderate': 0.30,
                'long': 0.25,
                'very_long': 0.15
            }
        })
        
        self._engine.set_cpd('booking_trend', {
            'booking_trend': {
                'increasing': 0.20,
                'stable': 0.40,
                'declining': 0.25,
                'sharp_declining': 0.15
            }
        })
        
        self._engine.set_cpd('customer_rating', {
            'customer_rating': {
                'low': 0.10,
                'medium': 0.30,
                'high': 0.40,
                'excellent': 0.20
            }
        })
        
        self._engine.set_cpd('auto_renewal', {
            'auto_renewal': {
                'yes': 0.60,
                'no': 0.40
            }
        })
        
        churn_cpd = {}
        risk_thresholds = self._config.get('churn_prediction.risk_thresholds', {
            'critical': 70,
            'high': 50,
            'medium': 30,
            'low': 0
        })
        
        for contract in ['very_close', 'close', 'medium', 'far']:
            for booking in ['recent', 'moderate', 'long', 'very_long']:
                for trend in ['increasing', 'stable', 'declining', 'sharp_declining']:
                    for rating in ['low', 'medium', 'high', 'excellent']:
                        for auto in ['yes', 'no']:
                            key = f"churn_risk|contract_days_remaining={contract},days_since_last_booking={booking},booking_trend={trend},customer_rating={rating},auto_renewal={auto}"
                            
                            risk_score = self._calculate_risk_score(contract, booking, trend, rating, auto)
                            
                            if risk_score >= risk_thresholds.get('critical', 70):
                                churn_cpd[key] = {'critical': 0.70, 'high': 0.20, 'medium': 0.08, 'low': 0.02}
                            elif risk_score >= risk_thresholds.get('high', 50):
                                churn_cpd[key] = {'critical': 0.15, 'high': 0.50, 'medium': 0.25, 'low': 0.10}
                            elif risk_score >= risk_thresholds.get('medium', 30):
                                churn_cpd[key] = {'critical': 0.05, 'high': 0.15, 'medium': 0.50, 'low': 0.30}
                            else:
                                churn_cpd[key] = {'critical': 0.01, 'high': 0.04, 'medium': 0.15, 'low': 0.80}
        
        self._engine.set_cpd('churn_risk', churn_cpd)
    
    def _calculate_risk_score(self, contract: str, booking: str, trend: str, rating: str, auto: str) -> int:
        weights = self._config.get('churn_prediction.rule_based_weights', {
            'contract_very_close': 30,
            'contract_close': 15,
            'no_booking_60d': 25,
            'no_booking_30d': 15,
            'trend_sharp_down': 25,
            'trend_down': 10,
            'rating_low': 20,
            'rating_medium': 5,
            'no_auto_renewal': 10
        })
        
        score = 0
        
        if contract == 'very_close':
            score += weights.get('contract_very_close', 30)
        elif contract == 'close':
            score += weights.get('contract_close', 15)
        
        if booking == 'very_long':
            score += weights.get('no_booking_60d', 25)
        elif booking == 'long':
            score += weights.get('no_booking_30d', 15)
        
        if trend == 'sharp_declining':
            score += weights.get('trend_sharp_down', 25)
        elif trend == 'declining':
            score += weights.get('trend_down', 10)
        
        if rating == 'low':
            score += weights.get('rating_low', 20)
        elif rating == 'medium':
            score += weights.get('rating_medium', 5)
        
        if auto == 'no':
            score += weights.get('no_auto_renewal', 10)
        
        return score
    
    def _features_to_evidence(self, features: Dict[str, Any]) -> Dict[str, str]:
        evidence = {}
        
        contract_days = features.get('contract_days_remaining', 999)
        evidence_mapping = self._config.get('churn_prediction.evidence_mapping', {})
        
        contract_config = evidence_mapping.get('contract_days_remaining', {})
        for state, config in contract_config.items():
            min_val = config.get('min', 0)
            max_val = config.get('max', float('inf'))
            if min_val <= contract_days < max_val:
                evidence['contract_days_remaining'] = state
                break
        else:
            evidence['contract_days_remaining'] = 'far'
        
        days_since = features.get('days_since_last_booking', 0)
        booking_config = evidence_mapping.get('days_since_last_booking', {})
        for state, config in booking_config.items():
            min_val = config.get('min', 0)
            max_val = config.get('max', float('inf'))
            if min_val <= days_since < max_val:
                evidence['days_since_last_booking'] = state
                break
        else:
            evidence['days_since_last_booking'] = 'recent'
        
        booking_trend = features.get('booking_trend_30d', 0)
        trend_config = evidence_mapping.get('booking_trend', {})
        for state, config in trend_config.items():
            min_val = config.get('min', -float('inf'))
            max_val = config.get('max', float('inf'))
            if min_val <= booking_trend < max_val:
                evidence['booking_trend'] = state
                break
        else:
            evidence['booking_trend'] = 'stable'
        
        rating = features.get('customer_rating', 3)
        rating_config = evidence_mapping.get('customer_rating', {})
        for state, config in rating_config.items():
            min_val = config.get('min', 0)
            max_val = config.get('max', float('inf'))
            if min_val <= rating < max_val:
                evidence['customer_rating'] = state
                break
        else:
            evidence['customer_rating'] = 'medium'
        
        auto_renewal = features.get('auto_renewal', 0)
        evidence['auto_renewal'] = 'yes' if auto_renewal else 'no'
        
        return evidence
    
    def predict_churn(self, features: Dict[str, Any], use_hybrid: bool = True) -> Dict[str, Any]:
        evidence = self._features_to_evidence(features)
        
        result = self._engine.predict('churn_risk', evidence)
        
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
            'confidence': round(result['confidence'], 4),
            'evidence': evidence,
            'engine_type': 'bayesian_network'
        }
    
    def predict(self, context: DecisionContext) -> DecisionResult:
        features = context.features
        churn_result = self.predict_churn(features)
        
        explanation = self._generate_explanation(churn_result, features)
        alternatives = self._generate_alternatives(churn_result, features)
        
        return DecisionResult(
            scenario=context.scenario,
            engine_type=self.engine_type.value,
            decision={
                'churn_probability': churn_result['churn_probability'],
                'risk_level': churn_result['risk_level'],
                'recommended_action': self._get_recommended_action(churn_result['risk_level'])
            },
            confidence=churn_result['confidence'],
            explanation=explanation,
            alternatives=alternatives,
            risk_assessment={
                'risk_level': churn_result['risk_level'],
                'risk_probabilities': churn_result['risk_probabilities'],
                'evidence': churn_result['evidence']
            },
            metadata={
                'features': features,
                'engine_specific': {'bayesian_result': churn_result}
            }
        )
    
    def _generate_explanation(self, result: Dict[str, Any], features: Dict[str, Any]) -> str:
        probability = result['churn_probability']
        risk_level = result['risk_level']
        evidence = result['evidence']
        
        explanations = []
        
        if risk_level == 'critical':
            explanations.append(f"客户流失风险为【极高】，流失概率约 {probability}%。")
        elif risk_level == 'high':
            explanations.append(f"客户流失风险为【高】，流失概率约 {probability}%。")
        elif risk_level == 'medium':
            explanations.append(f"客户流失风险为【中等】，流失概率约 {probability}%。")
        else:
            explanations.append(f"客户流失风险为【低】，流失概率约 {probability}%。")
        
        risk_factors = []
        if evidence.get('contract_days_remaining') in ['very_close', 'close']:
            if evidence['contract_days_remaining'] == 'very_close':
                risk_factors.append("合同即将到期（<30天）")
            else:
                risk_factors.append("合同接近到期（<60天）")
        
        if evidence.get('days_since_last_booking') in ['long', 'very_long']:
            if evidence['days_since_last_booking'] == 'very_long':
                risk_factors.append("长期未预订（>60天）")
            else:
                risk_factors.append("较长时间未预订（>30天）")
        
        if evidence.get('booking_trend') in ['declining', 'sharp_declining']:
            if evidence['booking_trend'] == 'sharp_declining':
                risk_factors.append("预订量大幅下降")
            else:
                risk_factors.append("预订量有所下降")
        
        if evidence.get('customer_rating') in ['low', 'medium']:
            if evidence['customer_rating'] == 'low':
                risk_factors.append("客户满意度较低")
        
        if evidence.get('auto_renewal') == 'no':
            risk_factors.append("未开启自动续约")
        
        if risk_factors:
            explanations.append("主要风险因素：" + "、".join(risk_factors) + "。")
        
        if probability >= 50:
            explanations.append("建议立即采取客户挽留措施，主动联系了解客户需求。")
        elif probability >= 30:
            explanations.append("建议加强客户关系维护，关注预订动态。")
        
        return "".join(explanations)
    
    def _generate_alternatives(self, result: Dict[str, Any], features: Dict[str, Any]) -> List[Dict[str, Any]]:
        alternatives = []
        probs = result['risk_probabilities']
        current_level = result['risk_level']
        
        risk_order = ['critical', 'high', 'medium', 'low']
        
        for risk in risk_order:
            if risk != current_level:
                prob = probs.get(risk, 0)
                if prob > 5:
                    alternatives.append({
                        'risk_level': risk,
                        'probability': prob,
                        'action': self._get_recommended_action(risk)
                    })
        
        return alternatives
    
    def _get_recommended_action(self, risk_level: str) -> str:
        actions = {
            'critical': '紧急挽留',
            'high': '主动联系',
            'medium': '定期维护',
            'low': '常规维护'
        }
        return actions.get(risk_level, '常规维护')
    
    def train(self, training_data: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        formatted_data = []
        
        for data in training_data:
            formatted_row = {}
            
            if 'contract_days_remaining' in data:
                evidence = self._features_to_evidence({'contract_days_remaining': data['contract_days_remaining']})
                formatted_row['contract_days_remaining'] = evidence.get('contract_days_remaining', 'far')
            
            if 'days_since_last_booking' in data:
                evidence = self._features_to_evidence({'days_since_last_booking': data['days_since_last_booking']})
                formatted_row['days_since_last_booking'] = evidence.get('days_since_last_booking', 'recent')
            
            if 'booking_trend_30d' in data:
                evidence = self._features_to_evidence({'booking_trend_30d': data['booking_trend_30d']})
                formatted_row['booking_trend'] = evidence.get('booking_trend', 'stable')
            
            if 'customer_rating' in data:
                evidence = self._features_to_evidence({'customer_rating': data['customer_rating']})
                formatted_row['customer_rating'] = evidence.get('customer_rating', 'medium')
            
            if 'auto_renewal' in data:
                formatted_row['auto_renewal'] = 'yes' if data['auto_renewal'] else 'no'
            
            if 'churn_risk' in data:
                formatted_row['churn_risk'] = data['churn_risk']
            
            formatted_data.append(formatted_row)
        
        smoothing = kwargs.get('smoothing', self._config.get('bayesian_network.smoothing', 1.0))
        self._engine.learn_parameters(formatted_data, smoothing)
        
        return {
            'status': 'success',
            'training_samples': len(training_data),
            'engine_type': self.engine_type.value,
            'smoothing': smoothing
        }
    
    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = self._engine.to_dict()
        with open(path, 'wb') as f:
            pickle.dump(data, f)
        self._model_path = path
    
    def load(self, path: str) -> None:
        with open(path, 'rb') as f:
            data = pickle.load(f)
        self._engine = BayesianNetworkCore.from_dict(data, self._config)
        self._model_path = path


bayesian_churn_engine = BayesianChurnEngine()
