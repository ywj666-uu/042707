import os
import pickle
from typing import Dict, List, Any, Optional
from datetime import date

from .interfaces import (
    IDecisionEngine, IChurnPredictionEngine, 
    DecisionContext, DecisionResult, EngineType
)
from .config import IConfiguration, get_config


class RuleBasedChurnEngine(IChurnPredictionEngine):
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
    
    @property
    def engine_type(self) -> EngineType:
        return EngineType.RULE_BASED
    
    @property
    def supported_scenarios(self) -> List[str]:
        return ['churn_prediction', 'risk_assessment']
    
    def can_handle(self, scenario: str) -> bool:
        return scenario in self.supported_scenarios
    
    def predict_churn(self, features: Dict[str, Any], use_hybrid: bool = True) -> Dict[str, Any]:
        weights = self._config.get('churn_prediction.rule_based_weights', {
            'contract_very_close': 30,
            'contract_close': 15,
            'contract_medium': 5,
            'no_booking_60d': 25,
            'no_booking_30d': 15,
            'trend_sharp_down': 20,
            'trend_down': 10,
            'cancellation_high': 10,
            'no_auto_renewal': 10,
            'rating_low': 15,
            'rating_medium': 5
        })
        
        score = 0
        
        contract_days = features.get('contract_days_remaining', 999)
        if contract_days < 30:
            score += weights.get('contract_very_close', 30)
        elif contract_days < 60:
            score += weights.get('contract_close', 15)
        elif contract_days < 90:
            score += weights.get('contract_medium', 5)
        
        days_since = features.get('days_since_last_booking', 0)
        if days_since > 60:
            score += weights.get('no_booking_60d', 25)
        elif days_since > 30:
            score += weights.get('no_booking_30d', 15)
        
        booking_trend = features.get('booking_trend_30d', 0)
        if booking_trend < -0.3:
            score += weights.get('trend_sharp_down', 20)
        elif booking_trend < -0.1:
            score += weights.get('trend_down', 10)
        
        cancellation_rate = features.get('cancellation_rate', 0)
        if cancellation_rate > 20:
            score += weights.get('cancellation_high', 10)
        
        if not features.get('auto_renewal', 0):
            score += weights.get('no_auto_renewal', 10)
        
        customer_rating = features.get('customer_rating', 3)
        if customer_rating <= 2:
            score += weights.get('rating_low', 15)
        elif customer_rating == 3:
            score += weights.get('rating_medium', 5)
        
        churn_probability = min(100, max(0, score))
        
        thresholds = self._config.get('churn_prediction.risk_thresholds', {
            'critical': 70,
            'high': 50,
            'medium': 30,
            'low': 0
        })
        
        if churn_probability >= thresholds.get('critical', 70):
            risk_level = 'critical'
        elif churn_probability >= thresholds.get('high', 50):
            risk_level = 'high'
        elif churn_probability >= thresholds.get('medium', 30):
            risk_level = 'medium'
        else:
            risk_level = 'low'
        
        risk_probabilities = self._calculate_risk_probabilities(churn_probability, thresholds)
        
        return {
            'churn_probability': round(churn_probability, 2),
            'risk_level': risk_level,
            'risk_probabilities': risk_probabilities,
            'confidence': self._calculate_confidence(features),
            'evidence': self._generate_evidence(features),
            'engine_type': 'rule_based',
            'rule_score': score
        }
    
    def _calculate_risk_probabilities(
        self, 
        churn_probability: float, 
        thresholds: Dict[str, int]
    ) -> Dict[str, float]:
        critical_thresh = thresholds.get('critical', 70)
        high_thresh = thresholds.get('high', 50)
        medium_thresh = thresholds.get('medium', 30)
        
        prob_critical = max(0, min(1, (churn_probability - high_thresh) / (critical_thresh - high_thresh))) if churn_probability > high_thresh else 0
        prob_high = max(0, min(1, (churn_probability - medium_thresh) / (high_thresh - medium_thresh))) if churn_probability > medium_thresh else 0
        prob_medium = max(0, min(1, churn_probability / medium_thresh)) if churn_probability > 0 else 0
        prob_low = 1 - prob_critical - prob_high * 0.5 - prob_medium * 0.3
        
        total = prob_critical + prob_high + prob_medium + prob_low
        if total > 0:
            prob_critical /= total
            prob_high /= total
            prob_medium /= total
            prob_low /= total
        
        return {
            'critical': round(prob_critical * 100, 2),
            'high': round(prob_high * 100, 2),
            'medium': round(prob_medium * 100, 2),
            'low': round(prob_low * 100, 2)
        }
    
    def _calculate_confidence(self, features: Dict[str, Any]) -> float:
        confidence = 0.6
        
        if features.get('rfm_score'):
            confidence += 0.1
        if features.get('total_bookings', 0) > 5:
            confidence += 0.1
        if features.get('avg_monthly_spent', 0) > 0:
            confidence += 0.05
        if features.get('customer_rating', 3) != 3:
            confidence += 0.05
        
        return min(0.95, max(0.5, confidence))
    
    def _generate_evidence(self, features: Dict[str, Any]) -> Dict[str, str]:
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
        
        return evidence
    
    def _get_recommended_action(self, risk_level: str) -> str:
        actions = {
            'critical': '紧急挽留',
            'high': '主动联系',
            'medium': '定期维护',
            'low': '常规维护'
        }
        return actions.get(risk_level, '常规维护')
    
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
                'evidence': churn_result['evidence'],
                'rule_score': churn_result.get('rule_score', 0)
            },
            metadata={
                'features': features,
                'engine_specific': {'rule_based_result': churn_result}
            }
        )
    
    def train(self, training_data: List[Dict[str, Any]], **kwargs) -> Dict[str, Any]:
        return {
            'status': 'info',
            'message': 'Rule-based engine does not require training',
            'training_samples': len(training_data),
            'engine_type': self.engine_type.value
        }
    
    def save(self, path: str) -> None:
        pass
    
    def load(self, path: str) -> None:
        pass


class RuleBasedRetentionEngine:
    def __init__(self, config: IConfiguration = None):
        self._config = config or get_config()
    
    def recommend_actions(self, features: Dict[str, Any], churn_probability: float = None) -> Dict[str, Any]:
        if churn_probability is None:
            churn_probability = self._estimate_churn_probability(features)
        
        actions = []
        
        action_config = self._config.get('retention.action_priorities', {
            'critical': [
                {'action': '紧急联系', 'priority': 'critical', 'success_rate': 0.40, 'cost': 'high'},
                {'action': '专属优惠方案', 'priority': 'critical', 'success_rate': 0.50, 'cost': 'high'}
            ],
            'high': [
                {'action': '主动回访', 'priority': 'high', 'success_rate': 0.30, 'cost': 'medium'},
                {'action': '定向推荐', 'priority': 'high', 'success_rate': 0.25, 'cost': 'low'}
            ],
            'medium': [
                {'action': '满意度调查', 'priority': 'medium', 'success_rate': 0.35, 'cost': 'medium'},
                {'action': '推广自动续约', 'priority': 'medium', 'success_rate': 0.20, 'cost': 'low'}
            ],
            'low': [
                {'action': '常规维护', 'priority': 'low', 'success_rate': 0.10, 'cost': 'low'}
            ]
        })
        
        triggers = self._config.get('retention.churn_triggers', {
            'contract_expiring': {'threshold_days': 60, 'action': '续约提醒与洽谈', 'priority': 'high'},
            'no_booking': {'threshold_days': 30, 'action': '定向推荐', 'priority': 'high'},
            'low_rating': {'threshold_rating': 2, 'action': '满意度调查', 'priority': 'high'}
        })
        
        if churn_probability >= 70:
            actions.extend(action_config.get('critical', []))
        elif churn_probability >= 50:
            actions.extend(action_config.get('high', []))
        elif churn_probability >= 30:
            actions.extend(action_config.get('medium', []))
        else:
            actions.extend(action_config.get('low', []))
        
        contract_days = features.get('contract_days_remaining', 999)
        contract_trigger = triggers.get('contract_expiring', {})
        if contract_days < contract_trigger.get('threshold_days', 60):
            actions.append({
                'action': contract_trigger.get('action', '续约提醒与洽谈'),
                'priority': contract_trigger.get('priority', 'high'),
                'description': f'合同剩余{contract_days}天即将到期',
                'trigger': 'contract_expiring'
            })
        
        days_since_booking = features.get('days_since_last_booking', 0)
        booking_trigger = triggers.get('no_booking', {})
        if days_since_booking > booking_trigger.get('threshold_days', 30):
            actions.append({
                'action': booking_trigger.get('action', '定向推荐'),
                'priority': booking_trigger.get('priority', 'high'),
                'description': f'已有{days_since_booking}天未进行预订',
                'trigger': 'no_booking'
            })
        
        rating = features.get('customer_rating', 3)
        rating_trigger = triggers.get('low_rating', {})
        if rating <= rating_trigger.get('threshold_rating', 2):
            actions.append({
                'action': rating_trigger.get('action', '满意度调查'),
                'priority': rating_trigger.get('priority', 'high'),
                'description': f'客户评分为{rating}星',
                'trigger': 'low_rating'
            })
        
        if not features.get('auto_renewal', False):
            actions.append({
                'action': '推广自动续约',
                'priority': 'medium',
                'description': '向客户介绍自动续约的便利性和额外优惠',
                'trigger': 'no_auto_renewal'
            })
        
        if not actions:
            actions.append({
                'action': '常规维护',
                'priority': 'low',
                'description': '保持正常的客户关系维护'
            })
        
        best_action = actions[0] if actions else {'action': '常规维护'}
        
        return {
            'recommended_action': best_action.get('action'),
            'action_details': best_action,
            'churn_probability': churn_probability,
            'all_actions': actions,
            'engine_type': 'rule_based'
        }
    
    def _estimate_churn_probability(self, features: Dict[str, Any]) -> float:
        score = 0
        
        contract_days = features.get('contract_days_remaining', 999)
        if contract_days < 30:
            score += 30
        elif contract_days < 60:
            score += 15
        
        days_since = features.get('days_since_last_booking', 0)
        if days_since > 60:
            score += 25
        elif days_since > 30:
            score += 15
        
        booking_trend = features.get('booking_trend_30d', 0)
        if booking_trend < -0.3:
            score += 20
        elif booking_trend < -0.1:
            score += 10
        
        rating = features.get('customer_rating', 3)
        if rating <= 2:
            score += 15
        elif rating == 3:
            score += 5
        
        return min(100, max(0, score))


rule_based_churn_engine = RuleBasedChurnEngine()
rule_based_retention_engine = RuleBasedRetentionEngine()
