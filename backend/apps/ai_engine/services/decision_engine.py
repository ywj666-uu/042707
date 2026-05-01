import os
import json
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, date
import numpy as np

from django.conf import settings
from django.db.models import Avg, Count, Sum

from .bayesian_network import churn_bayesian_network, BayesianNetworkEngine, BayesianNode
from .reinforcement_learning import rl_decision_engine, RLDecisionEngine

from apps.customers.models import Customer, ChurnPrediction
from apps.bookings.models import Booking
from apps.spaces.models import Space
from apps.billing.models import Invoice, Payment


@dataclass
class DecisionResult:
    scenario: str
    engine_type: str
    decision: Dict[str, Any]
    confidence: float
    explanation: str
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    risk_assessment: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)


class HybridDecisionEngine:
    def __init__(self):
        self.bayesian_engine = churn_bayesian_network
        self.rl_engine = rl_decision_engine
        
        self.model_path = os.path.join(settings.BASE_DIR, 'ml_models', 'ai_engine')
        os.makedirs(self.model_path, exist_ok=True)
    
    def predict_churn(
        self,
        customer: Customer,
        use_hybrid: bool = True
    ) -> DecisionResult:
        features = self._extract_customer_features(customer)
        
        bayesian_result = self.bayesian_engine.predict_churn(features)
        
        if use_hybrid:
            rule_based_score = self._rule_based_churn_score(features)
            
            bayesian_prob = bayesian_result['churn_probability']
            hybrid_prob = bayesian_prob * 0.7 + rule_based_score * 0.3
            
            bayesian_result['churn_probability'] = round(hybrid_prob, 2)
            bayesian_result['engine_type'] = 'hybrid'
        
        explanation = self._generate_churn_explanation(bayesian_result, features)
        
        risk_levels = {
            'critical': {'level': 'critical', 'threshold': 70, 'action': '紧急挽留'},
            'high': {'level': 'high', 'threshold': 50, 'action': '主动联系'},
            'medium': {'level': 'medium', 'threshold': 30, 'action': '定期维护'},
            'low': {'level': 'low', 'threshold': 0, 'action': '常规维护'}
        }
        
        risk_level = bayesian_result['risk_level']
        risk_info = risk_levels.get(risk_level, risk_levels['low'])
        
        alternatives = self._generate_churn_alternatives(features, bayesian_result)
        
        return DecisionResult(
            scenario='churn_prediction',
            engine_type=bayesian_result['engine_type'],
            decision={
                'churn_probability': bayesian_result['churn_probability'],
                'risk_level': risk_level,
                'recommended_action': risk_info['action']
            },
            confidence=bayesian_result['confidence'],
            explanation=explanation,
            alternatives=alternatives,
            risk_assessment={
                'risk_level': risk_level,
                'risk_probabilities': bayesian_result['risk_probabilities'],
                'evidence': bayesian_result['evidence']
            },
            metadata={
                'features': features,
                'extracted_at': datetime.now().isoformat()
            }
        )
    
    def recommend_pricing(
        self,
        customer: Customer,
        features: Dict[str, Any] = None
    ) -> DecisionResult:
        if features is None:
            features = self._extract_customer_features(customer)
        
        pricing_features = {
            'contract_days_remaining': features.get('contract_days_remaining', 180),
            'customer_value_score': features.get('customer_value_score', 0.5),
            'churn_probability': features.get('churn_probability', 30),
            'competitor_activity_score': 0.3,
            'historical_discount_rate': features.get('historical_discount_rate', 0.05),
            'avg_monthly_spend_normalized': features.get('avg_monthly_spend_normalized', 0.5),
            'loyalty_score': features.get('loyalty_score', 0.5),
            'interaction_frequency_score': features.get('interaction_frequency_score', 0.5)
        }
        
        dqn_result = self.rl_engine.get_pricing_recommendation(pricing_features, use_ppo=False)
        ppo_result = self.rl_engine.get_pricing_recommendation(pricing_features, use_ppo=True)
        
        if dqn_result['recommended_discount'] == ppo_result['recommended_discount']:
            final_discount = dqn_result['recommended_discount']
            final_label = dqn_result['recommended_label']
            confidence = 0.9
        else:
            dqn_renewal = dqn_result['estimated_renewal_probability']
            ppo_renewal = ppo_result['estimated_renewal_probability']
            
            if dqn_renewal >= ppo_renewal:
                final_discount = dqn_result['recommended_discount']
                final_label = dqn_result['recommended_label']
            else:
                final_discount = ppo_result['recommended_discount']
                final_label = ppo_result['recommended_label']
            
            confidence = 0.7
        
        explanation = self._generate_pricing_explanation(
            final_discount, pricing_features, dqn_result, ppo_result
        )
        
        alternatives = []
        seen_discounts = set()
        
        for rec in dqn_result['all_recommendations'] + ppo_result['all_recommendations']:
            if rec['discount'] not in seen_discounts:
                alternatives.append({
                    'discount': rec['discount'],
                    'label': rec['label'],
                    'estimated_renewal_probability': rec['estimated_renewal_probability'],
                    'source': 'dqn' if rec in dqn_result['all_recommendations'] else 'ppo'
                })
                seen_discounts.add(rec['discount'])
        
        alternatives.sort(key=lambda x: x['estimated_renewal_probability'], reverse=True)
        
        return DecisionResult(
            scenario='pricing_recommendation',
            engine_type='hybrid_rl',
            decision={
                'recommended_discount': final_discount,
                'recommended_label': final_label,
                'estimated_renewal_probability': max(
                    dqn_result['estimated_renewal_probability'],
                    ppo_result['estimated_renewal_probability']
                )
            },
            confidence=confidence,
            explanation=explanation,
            alternatives=alternatives,
            risk_assessment={
                'no_discount_renewal_prob': alternatives[-1]['estimated_renewal_probability'] if alternatives else 30,
                'max_discount_renewal_prob': alternatives[0]['estimated_renewal_probability'] if alternatives else 80
            },
            metadata={
                'dqn_result': dqn_result,
                'ppo_result': ppo_result,
                'features': pricing_features
            }
        )
    
    def recommend_retention_actions(
        self,
        customer: Customer,
        churn_probability: float = None
    ) -> DecisionResult:
        if churn_probability is None:
            churn_result = self.predict_churn(customer)
            churn_probability = churn_result.decision['churn_probability']
        
        features = self._extract_customer_features(customer)
        
        actions = []
        
        if churn_probability >= 70:
            actions.append({
                'action': '紧急联系',
                'priority': 'critical',
                'description': '立即安排专属客户经理与客户进行深度沟通',
                'estimated_success_rate': 0.4,
                'cost': 'high'
            })
            actions.append({
                'action': '专属优惠方案',
                'priority': 'critical',
                'description': '提供定制化续约优惠，可包含价格折扣或增值服务',
                'estimated_success_rate': 0.5,
                'cost': 'high'
            })
        
        if churn_probability >= 50:
            actions.append({
                'action': '主动回访',
                'priority': 'high',
                'description': '主动联系客户，了解未预订原因和潜在不满点',
                'estimated_success_rate': 0.3,
                'cost': 'medium'
            })
            
            if features.get('days_since_last_booking', 0) > 30:
                actions.append({
                    'action': '定向推荐',
                    'priority': 'high',
                    'description': '基于客户历史偏好推送空间推荐和限时优惠活动',
                    'estimated_success_rate': 0.25,
                    'cost': 'low'
                })
        
        if features.get('customer_rating', 3) <= 2:
            actions.append({
                'action': '满意度调查',
                'priority': 'high',
                'description': '进行深入的客户满意度调查，识别具体不满点',
                'estimated_success_rate': 0.35,
                'cost': 'medium'
            })
        
        if features.get('contract_days_remaining', 999) < 60:
            actions.append({
                'action': '续约提醒与洽谈',
                'priority': 'high',
                'description': '主动提醒合同即将到期，提供续约方案对比',
                'estimated_success_rate': 0.4,
                'cost': 'medium'
            })
        
        if not features.get('auto_renewal', False):
            actions.append({
                'action': '推广自动续约',
                'priority': 'medium',
                'description': '向客户介绍自动续约的便利性和额外优惠',
                'estimated_success_rate': 0.2,
                'cost': 'low'
            })
        
        actions.append({
            'action': '常规维护',
            'priority': 'low',
            'description': '保持正常的客户关系维护，定期推送活动信息',
            'estimated_success_rate': 0.1,
            'cost': 'low'
        })
        
        if actions:
            best_action = actions[0]
        else:
            best_action = {'action': '常规维护', 'priority': 'low', 'description': '保持正常客户关系维护'}
        
        explanation = self._generate_retention_explanation(churn_probability, features, actions)
        
        return DecisionResult(
            scenario='retention_recommendation',
            engine_type='rule_based_with_probability',
            decision={
                'recommended_action': best_action.get('action'),
                'action_details': best_action,
                'churn_probability': churn_probability
            },
            confidence=self._calculate_retention_confidence(churn_probability, features),
            explanation=explanation,
            alternatives=actions[1:5] if len(actions) > 1 else [],
            risk_assessment={
                'churn_probability': churn_probability,
                'no_action_churn_risk': min(95, churn_probability * 1.2)
            },
            metadata={
                'features': features,
                'all_actions_count': len(actions)
            }
        )
    
    def _extract_customer_features(self, customer: Customer) -> Dict[str, Any]:
        today = date.today()
        
        features = {}
        
        contract_days_remaining = customer.get_contract_days_remaining()
        features['contract_days_remaining'] = contract_days_remaining if contract_days_remaining is not None else 999
        
        if customer.latest_booking_date:
            days_since_last_booking = (today - customer.latest_booking_date).days
        else:
            days_since_last_booking = 999
        features['days_since_last_booking'] = days_since_last_booking
        
        features['total_bookings'] = customer.total_bookings or 0
        features['total_spent'] = float(customer.total_spent) if customer.total_spent else 0
        features['avg_monthly_spent'] = float(customer.avg_monthly_spent) if customer.avg_monthly_spent else 0
        
        lifetime_months = customer.get_customer_lifetime_months()
        features['customer_lifetime_months'] = lifetime_months
        
        bookings_30d = Booking.objects.filter(
            customer=customer,
            start_time__date__gte=today - date(year=1, month=1, day=1).replace(year=today.year) if hasattr(today, 'replace') else today
        ).count()
        bookings_90d = Booking.objects.filter(
            customer=customer,
            start_time__date__gte=today - date(year=1, month=1, day=1).replace(year=today.year) if hasattr(today, 'replace') else today
        ).count()
        
        features['bookings_30d'] = bookings_30d
        features['bookings_90d'] = bookings_90d
        
        if bookings_90d > 0:
            features['booking_trend_30d'] = (bookings_30d * 3) / bookings_90d - 1
        else:
            features['booking_trend_30d'] = 0
        
        if customer.profile:
            profile = customer.profile
            features['cancellation_rate'] = float(profile.cancellation_rate)
            features['no_show_rate'] = float(profile.no_show_rate)
            features['booking_frequency'] = float(profile.booking_frequency_per_month)
            features['rfm_score'] = profile.rfm_score
            features['loyalty_score'] = float(profile.loyalty_score)
        else:
            features['cancellation_rate'] = 0
            features['no_show_rate'] = 0
            features['booking_frequency'] = 0
            features['rfm_score'] = 0
            features['loyalty_score'] = 0.5
        
        total_bookings_all = Booking.objects.filter(customer=customer).count()
        cancelled_bookings = Booking.objects.filter(
            customer=customer,
            status=Booking.STATUS_CANCELLED
        ).count()
        
        if total_bookings_all > 0:
            features['historical_cancellation_rate'] = cancelled_bookings / total_bookings_all * 100
        else:
            features['historical_cancellation_rate'] = 0
        
        features['auto_renewal'] = 1 if customer.auto_renewal else 0
        features['customer_rating'] = customer.rating if customer.rating else 3
        
        if features['avg_monthly_spent'] > 0:
            features['avg_monthly_spend_normalized'] = min(1.0, features['avg_monthly_spent'] / 10000)
        else:
            features['avg_monthly_spend_normalized'] = 0.5
        
        features['customer_value_score'] = (
            (features['rfm_score'] or 50) / 100 * 0.4 +
            features['loyalty_score'] * 0.3 +
            features['avg_monthly_spend_normalized'] * 0.3
        )
        
        features['historical_discount_rate'] = self._calculate_historical_discount(customer)
        
        features['interaction_frequency_score'] = min(1.0, features['booking_frequency'] / 4)
        
        return features
    
    def _calculate_historical_discount(self, customer: Customer) -> float:
        invoices = Invoice.objects.filter(customer=customer)
        if not invoices.exists():
            return 0.05
        
        total_amount = sum(inv.total_amount or 0 for inv in invoices)
        total_discount = sum(inv.discount_amount or 0 for inv in invoices)
        
        if total_amount > 0:
            return total_discount / total_amount
        return 0.05
    
    def _rule_based_churn_score(self, features: Dict[str, Any]) -> float:
        score = 0
        
        if features['contract_days_remaining'] < 30:
            score += 30
        elif features['contract_days_remaining'] < 60:
            score += 15
        elif features['contract_days_remaining'] < 90:
            score += 5
        
        if features['days_since_last_booking'] > 60:
            score += 25
        elif features['days_since_last_booking'] > 30:
            score += 15
        
        if features['booking_trend_30d'] < -0.3:
            score += 20
        elif features['booking_trend_30d'] < -0.1:
            score += 10
        
        if features['cancellation_rate'] > 20:
            score += 10
        
        if not features['auto_renewal']:
            score += 10
        
        if features['customer_rating'] <= 2:
            score += 15
        elif features['customer_rating'] == 3:
            score += 5
        
        return min(100, max(0, score))
    
    def _generate_churn_explanation(
        self,
        result: Dict[str, Any],
        features: Dict[str, Any]
    ) -> str:
        probability = result['churn_probability']
        risk_level = result['risk_level']
        
        explanations = []
        
        if risk_level == 'critical':
            explanations.append(f"客户流失风险为【极高】，流失概率约 {probability}%。")
        elif risk_level == 'high':
            explanations.append(f"客户流失风险为【高】，流失概率约 {probability}%。")
        elif risk_level == 'medium':
            explanations.append(f"客户流失风险为【中等】，流失概率约 {probability}%。")
        else:
            explanations.append(f"客户流失风险为【低】，流失概率约 {probability}%。")
        
        evidence = result.get('evidence', {})
        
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
    
    def _generate_pricing_explanation(
        self,
        discount: float,
        features: Dict[str, Any],
        dqn_result: Dict[str, Any],
        ppo_result: Dict[str, Any]
    ) -> str:
        explanations = []
        
        discount_labels = {
            0: "不提供折扣",
            0.05: "提供5%的折扣",
            0.10: "提供10%的折扣",
            0.15: "提供15%的折扣",
            0.20: "提供20%的折扣"
        }
        
        label = discount_labels.get(discount, f"提供{discount*100}%的折扣")
        explanations.append(f"推荐{label}。")
        
        renewal_prob = max(
            dqn_result['estimated_renewal_probability'],
            ppo_result['estimated_renewal_probability']
        )
        explanations.append(f"预计续约成功率约为 {renewal_prob}%。")
        
        churn_prob = features.get('churn_probability', 30)
        if churn_prob >= 50:
            explanations.append(f"鉴于客户当前流失概率较高（{churn_prob}%），适度的价格优惠有助于提升续约意愿。")
        
        customer_value = features.get('customer_value_score', 0.5)
        if customer_value >= 0.7:
            explanations.append("该客户价值较高，建议重点维护。")
        
        if discount == 0:
            explanations.append("综合评估后，认为无需提供折扣即可维持较高续约概率。")
        elif discount <= 0.10:
            explanations.append("建议提供适度折扣以平衡续约成功率和收入影响。")
        else:
            explanations.append("考虑到客户流失风险，建议提供较大力度的折扣以挽留客户。")
        
        return "".join(explanations)
    
    def _generate_retention_explanation(
        self,
        churn_probability: float,
        features: Dict[str, Any],
        actions: List[Dict[str, Any]]
    ) -> str:
        explanations = []
        
        explanations.append(f"客户当前流失概率为 {churn_probability:.1f}%。")
        
        if churn_probability >= 70:
            explanations.append("流失风险极高，建议立即采取紧急挽留措施。")
        elif churn_probability >= 50:
            explanations.append("流失风险较高，建议主动联系客户了解情况。")
        elif churn_probability >= 30:
            explanations.append("存在一定流失风险，建议加强客户关系维护。")
        
        high_priority_actions = [a for a in actions if a.get('priority') in ['critical', 'high']]
        if high_priority_actions:
            explanations.append(f"推荐优先采取的措施：{high_priority_actions[0].get('action', '')}。")
        
        return "".join(explanations)
    
    def _calculate_retention_confidence(
        self,
        churn_probability: float,
        features: Dict[str, Any]
    ) -> float:
        base_confidence = 0.7
        
        if churn_probability >= 70 or churn_probability <= 20:
            base_confidence += 0.15
        
        data_completeness = 0
        if features.get('rfm_score'):
            data_completeness += 0.3
        if features.get('loyalty_score'):
            data_completeness += 0.2
        if features.get('total_bookings', 0) > 5:
            data_completeness += 0.3
        if features.get('customer_rating', 3) != 3:
            data_completeness += 0.2
        
        base_confidence += min(0.15, data_completeness * 0.15)
        
        return min(0.95, max(0.5, base_confidence))
    
    def _generate_churn_alternatives(
        self,
        features: Dict[str, Any],
        bayesian_result: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        alternatives = []
        probs = bayesian_result.get('risk_probabilities', {})
        
        risk_order = ['critical', 'high', 'medium', 'low']
        
        for risk in risk_order:
            if risk != bayesian_result.get('risk_level'):
                prob = probs.get(risk, 0)
                if prob > 5:
                    alternatives.append({
                        'risk_level': risk,
                        'probability': prob,
                        'action': self._get_risk_action(risk)
                    })
        
        return alternatives
    
    def _get_risk_action(self, risk_level: str) -> str:
        actions = {
            'critical': '紧急挽留',
            'high': '主动联系',
            'medium': '定期维护',
            'low': '常规维护'
        }
        return actions.get(risk_level, '常规维护')
    
    def train_churn_model(self, training_data: List[Dict[str, Any]]) -> Dict[str, Any]:
        self.bayesian_engine.train(training_data)
        
        return {
            'status': 'success',
            'training_samples': len(training_data),
            'engine_type': 'bayesian_network'
        }
    
    def train_rl_agents(self, n_episodes: int = 1000) -> Dict[str, Any]:
        dqn_metrics = self.rl_engine.train_dqn(n_episodes=n_episodes, verbose=False)
        ppo_metrics = self.rl_engine.train_ppo(n_episodes=n_episodes, verbose=False)
        
        self.rl_engine.save_models(self.model_path)
        
        return {
            'status': 'success',
            'dqn_metrics': dqn_metrics,
            'ppo_metrics': ppo_metrics,
            'model_path': self.model_path
        }
    
    def load_models(self) -> None:
        self.rl_engine.load_models(self.model_path)


hybrid_decision_engine = HybridDecisionEngine()
