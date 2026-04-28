import os
from typing import Dict, List, Any, Optional, Type
from datetime import date

from .interfaces import (
    IDecisionEngine, IChurnPredictionEngine, IPricingEngine,
    IRetentionEngine, ICustomerFeatureExtractor,
    DecisionContext, DecisionResult, EngineType
)
from .config import IConfiguration, get_config, StrategyFactory
from .repositories import CustomerFeatureExtractor, get_feature_extractor
from .bayesian_engine import BayesianChurnEngine, bayesian_churn_engine
from .rule_engine import RuleBasedChurnEngine, RuleBasedRetentionEngine, rule_based_churn_engine, rule_based_retention_engine
from .rl_engine import RLPricingEngine, rl_pricing_engine


class HybridChurnEngine(IChurnPredictionEngine):
    def __init__(
        self,
        config: IConfiguration = None,
        bayesian_engine: IChurnPredictionEngine = None,
        rule_engine: IChurnPredictionEngine = None,
        feature_extractor: ICustomerFeatureExtractor = None
    ):
        self._config = config or get_config()
        self._bayesian_engine = bayesian_engine or bayesian_churn_engine
        self._rule_engine = rule_engine or rule_based_churn_engine
        self._feature_extractor = feature_extractor or get_feature_extractor()
        
        weights = self._config.get('churn_prediction.hybrid_weights', {
            'bayesian': 0.7,
            'rule_based': 0.3
        })
        self._bayesian_weight = weights.get('bayesian', 0.7)
        self._rule_weight = weights.get('rule_based', 0.3)
    
    @property
    def engine_type(self) -> EngineType:
        return EngineType.HYBRID
    
    @property
    def supported_scenarios(self) -> List[str]:
        return ['churn_prediction', 'risk_assessment']
    
    def can_handle(self, scenario: str) -> bool:
        return scenario in self.supported_scenarios
    
    def predict_churn(self, features: Dict[str, Any], use_hybrid: bool = True) -> Dict[str, Any]:
        if not use_hybrid:
            return self._bayesian_engine.predict_churn(features)
        
        bayesian_result = self._bayesian_engine.predict_churn(features)
        rule_result = self._rule_engine.predict_churn(features)
        
        hybrid_probability = (
            bayesian_result['churn_probability'] * self._bayesian_weight +
            rule_result['churn_probability'] * self._rule_weight
        )
        
        thresholds = self._config.get('churn_prediction.risk_thresholds', {
            'critical': 70,
            'high': 50,
            'medium': 30,
            'low': 0
        })
        
        if hybrid_probability >= thresholds.get('critical', 70):
            risk_level = 'critical'
        elif hybrid_probability >= thresholds.get('high', 50):
            risk_level = 'high'
        elif hybrid_probability >= thresholds.get('medium', 30):
            risk_level = 'medium'
        else:
            risk_level = 'low'
        
        bayesian_probs = bayesian_result.get('risk_probabilities', {})
        rule_probs = rule_result.get('risk_probabilities', {})
        
        hybrid_probs = {}
        for risk_level_key in ['critical', 'high', 'medium', 'low']:
            hybrid_probs[risk_level_key] = (
                bayesian_probs.get(risk_level_key, 0) * self._bayesian_weight +
                rule_probs.get(risk_level_key, 0) * self._rule_weight
            )
        
        hybrid_confidence = (
            bayesian_result.get('confidence', 0.5) * self._bayesian_weight +
            rule_result.get('confidence', 0.5) * self._rule_weight
        )
        
        return {
            'churn_probability': round(hybrid_probability, 2),
            'risk_level': risk_level,
            'risk_probabilities': {
                'critical': round(hybrid_probs.get('critical', 0), 2),
                'high': round(hybrid_probs.get('high', 0), 2),
                'medium': round(hybrid_probs.get('medium', 0), 2),
                'low': round(hybrid_probs.get('low', 0), 2)
            },
            'confidence': round(hybrid_confidence, 4),
            'evidence': bayesian_result.get('evidence', {}),
            'engine_type': 'hybrid',
            'bayesian_result': bayesian_result,
            'rule_result': rule_result,
            'weights': {
                'bayesian': self._bayesian_weight,
                'rule_based': self._rule_weight
            }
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
                'engine_specific': {
                    'hybrid_result': churn_result,
                    'weights': churn_result.get('weights', {})
                }
            }
        )
    
    def _generate_explanation(self, result: Dict[str, Any], features: Dict[str, Any]) -> str:
        probability = result['churn_probability']
        risk_level = result['risk_level']
        evidence = result.get('evidence', {})
        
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
        bayesian_result = self._bayesian_engine.train(training_data, **kwargs)
        
        return {
            'status': 'success',
            'training_samples': len(training_data),
            'engine_type': self.engine_type.value,
            'bayesian_training_result': bayesian_result
        }
    
    def save(self, path: str) -> None:
        bayesian_path = os.path.join(path, 'bayesian_engine.pkl')
        self._bayesian_engine.save(bayesian_path)
    
    def load(self, path: str) -> None:
        bayesian_path = os.path.join(path, 'bayesian_engine.pkl')
        if os.path.exists(bayesian_path):
            self._bayesian_engine.load(bayesian_path)


class HybridDecisionEngine:
    def __init__(
        self,
        config: IConfiguration = None,
        churn_engine: IChurnPredictionEngine = None,
        pricing_engine: IPricingEngine = None,
        retention_engine = None,
        feature_extractor: ICustomerFeatureExtractor = None,
        strategy_factory: StrategyFactory = None
    ):
        self._config = config or get_config()
        self._churn_engine = churn_engine or HybridChurnEngine(self._config)
        self._pricing_engine = pricing_engine or rl_pricing_engine
        self._retention_engine = retention_engine or rule_based_retention_engine
        self._feature_extractor = feature_extractor or get_feature_extractor()
        self._factory = strategy_factory
        
        self._model_path = os.path.join(
            getattr(__import__('django.conf').settings, 'BASE_DIR', '.'),
            'ml_models', 'ai_engine'
        )
        os.makedirs(self._model_path, exist_ok=True)
    
    @property
    def churn_engine(self) -> IChurnPredictionEngine:
        return self._churn_engine
    
    @property
    def pricing_engine(self) -> IPricingEngine:
        return self._pricing_engine
    
    @property
    def retention_engine(self):
        return self._retention_engine
    
    @property
    def feature_extractor(self) -> ICustomerFeatureExtractor:
        return self._feature_extractor
    
    def extract_features_from_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._feature_extractor.extract_from_dict(data)
    
    def predict_churn(self, features: Dict[str, Any], use_hybrid: bool = True) -> Dict[str, Any]:
        return self._churn_engine.predict_churn(features, use_hybrid)
    
    def recommend_pricing(self, features: Dict[str, Any]) -> Dict[str, Any]:
        return self._pricing_engine.recommend_discount(features)
    
    def recommend_retention_actions(self, features: Dict[str, Any], churn_probability: float = None) -> Dict[str, Any]:
        return self._retention_engine.recommend_actions(features, churn_probability)
    
    def predict(self, scenario: str, features: Dict[str, Any]) -> DecisionResult:
        context = DecisionContext(
            scenario=scenario,
            features=features
        )
        
        if scenario in ['churn_prediction', 'risk_assessment']:
            return self._churn_engine.predict(context)
        elif scenario in ['pricing_recommendation', 'discount_optimization']:
            return self._pricing_engine.predict(context)
        else:
            raise ValueError(f"Unsupported scenario: {scenario}")
    
    def train_churn_model(self, training_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        return self._churn_engine.train(training_data)
    
    def train_pricing_agent(self, n_episodes: int = 1000, **kwargs) -> Dict[str, Any]:
        return self._pricing_engine.train(n_episodes=n_episodes, **kwargs)
    
    def save_models(self) -> None:
        churn_path = os.path.join(self._model_path, 'churn_engine')
        os.makedirs(churn_path, exist_ok=True)
        self._churn_engine.save(churn_path)
        
        pricing_path = os.path.join(self._model_path, 'pricing_engine.pkl')
        self._pricing_engine.save(pricing_path)
    
    def load_models(self) -> None:
        churn_path = os.path.join(self._model_path, 'churn_engine')
        if os.path.exists(churn_path):
            self._churn_engine.load(churn_path)
        
        pricing_path = os.path.join(self._model_path, 'pricing_engine.pkl')
        if os.path.exists(pricing_path):
            self._pricing_engine.load(pricing_path)


hybrid_decision_engine = HybridDecisionEngine()
