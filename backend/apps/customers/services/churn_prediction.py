import os
import joblib
import numpy as np
import pandas as pd
from datetime import date, timedelta
from django.conf import settings
from django.db.models import Count, Sum, Avg
from django.db.models.functions import TruncMonth
from ..models import Customer, ChurnPrediction, CustomerProfile
from apps.bookings.models import Booking


class ChurnPredictionService:
    MODEL_PATH = os.path.join(settings.BASE_DIR, 'ml_models', 'churn_model.pkl')
    SCALER_PATH = os.path.join(settings.BASE_DIR, 'ml_models', 'churn_scaler.pkl')
    
    def __init__(self):
        self.model = None
        self.scaler = None
        self._load_model()
    
    def _load_model(self):
        try:
            if os.path.exists(self.MODEL_PATH):
                self.model = joblib.load(self.MODEL_PATH)
            if os.path.exists(self.SCALER_PATH):
                self.scaler = joblib.load(self.SCALER_PATH)
        except Exception as e:
            print(f"Warning: Could not load ML model: {e}")
            self.model = None
            self.scaler = None
    
    def extract_features(self, customer):
        today = date.today()
        
        features = {}
        
        contract_days_remaining = customer.get_contract_days_remaining()
        features['contract_days_remaining'] = contract_days_remaining if contract_days_remaining is not None else 999
        
        if customer.latest_booking_date:
            days_since_last_booking = (today - customer.latest_booking_date).days
        else:
            days_since_last_booking = 999
        features['days_since_last_booking'] = days_since_last_booking
        
        features['total_bookings'] = customer.total_bookings
        features['total_spent'] = float(customer.total_spent) if customer.total_spent else 0
        features['avg_monthly_spent'] = float(customer.avg_monthly_spent) if customer.avg_monthly_spent else 0
        
        lifetime_months = customer.get_customer_lifetime_months()
        features['customer_lifetime_months'] = lifetime_months
        
        bookings_30d = Booking.objects.filter(
            customer=customer,
            start_time__gte=today - timedelta(days=30)
        ).count()
        
        bookings_90d = Booking.objects.filter(
            customer=customer,
            start_time__gte=today - timedelta(days=90)
        ).count()
        
        features['bookings_30d'] = bookings_30d
        features['bookings_90d'] = bookings_90d
        
        if bookings_90d > 0:
            features['booking_trend_30d'] = (bookings_30d * 3) / bookings_90d - 1
        else:
            features['booking_trend_30d'] = 0
        
        spent_30d = Booking.objects.filter(
            customer=customer,
            start_time__gte=today - timedelta(days=30)
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        spent_90d = Booking.objects.filter(
            customer=customer,
            start_time__gte=today - timedelta(days=90)
        ).aggregate(total=Sum('total_amount'))['total'] or 0
        
        features['spent_30d'] = float(spent_30d)
        features['spent_90d'] = float(spent_90d)
        
        if spent_90d > 0:
            features['spending_trend_30d'] = (float(spent_30d) * 3) / float(spent_90d) - 1
        else:
            features['spending_trend_30d'] = 0
        
        if customer.profile:
            profile = customer.profile
            features['cancellation_rate'] = float(profile.cancellation_rate)
            features['no_show_rate'] = float(profile.no_show_rate)
            features['booking_frequency'] = float(profile.booking_frequency_per_month)
            features['rfm_score'] = profile.rfm_score
            features['loyalty_score'] = float(profile.loyalty_score)
            features['interaction_count_30d'] = profile.interaction_count_30d
        else:
            features['cancellation_rate'] = 0
            features['no_show_rate'] = 0
            features['booking_frequency'] = 0
            features['rfm_score'] = 0
            features['loyalty_score'] = 0
            features['interaction_count_30d'] = 0
        
        total_bookings_all = Booking.objects.filter(customer=customer).count()
        cancelled_bookings = Booking.objects.filter(
            customer=customer,
            status=Booking.STATUS_CANCELLED
        ).count()
        
        if total_bookings_all > 0:
            features['historical_cancellation_rate'] = cancelled_bookings / total_bookings_all * 100
        else:
            features['historical_cancellation_rate'] = 0
        
        is_auto_renewal = 1 if customer.auto_renewal else 0
        features['auto_renewal'] = is_auto_renewal
        
        rating = customer.rating if customer.rating else 3
        features['customer_rating'] = rating
        
        return features
    
    def predict_churn_probability(self, customer):
        features = self.extract_features(customer)
        
        if self.model and self.scaler:
            feature_array = np.array([[
                features['contract_days_remaining'],
                features['days_since_last_booking'],
                features['total_bookings'],
                features['total_spent'],
                features['avg_monthly_spent'],
                features['customer_lifetime_months'],
                features['bookings_30d'],
                features['booking_trend_30d'],
                features['spending_trend_30d'],
                features['cancellation_rate'],
                features['rfm_score'],
                features['auto_renewal'],
                features['customer_rating']
            ]])
            
            scaled_features = self.scaler.transform(feature_array)
            probability = self.model.predict_proba(scaled_features)[0][1]
            churn_probability = round(probability * 100, 2)
        else:
            churn_probability = self._rule_based_prediction(features)
        
        risk_factors = self._identify_risk_factors(features, customer)
        recommended_actions = self._generate_recommendations(risk_factors, churn_probability)
        
        return {
            'churn_probability': churn_probability,
            'features': features,
            'risk_factors': risk_factors,
            'recommended_actions': recommended_actions,
            'contract_end_days': features['contract_days_remaining'],
            'days_since_last_booking': features['days_since_last_booking'],
            'booking_trend_30d': round(features['booking_trend_30d'] * 100, 2),
            'spending_trend_30d': round(features['spending_trend_30d'] * 100, 2),
            'engagement_score': self._calculate_engagement_score(features),
            'satisfaction_score': self._calculate_satisfaction_score(features, customer)
        }
    
    def _rule_based_prediction(self, features):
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
        
        if features['spending_trend_30d'] < -0.3:
            score += 15
        elif features['spending_trend_30d'] < -0.1:
            score += 8
        
        if features['cancellation_rate'] > 20:
            score += 10
        
        if not features['auto_renewal']:
            score += 10
        
        if features['customer_rating'] <= 2:
            score += 15
        elif features['customer_rating'] == 3:
            score += 5
        
        return min(100, max(0, score))
    
    def _identify_risk_factors(self, features, customer):
        risk_factors = []
        
        if features['contract_days_remaining'] < 30:
            risk_factors.append({
                'factor': '合同即将到期',
                'severity': 'high',
                'description': f'合同剩余{features["contract_days_remaining"]}天即将到期'
            })
        elif features['contract_days_remaining'] < 60:
            risk_factors.append({
                'factor': '合同接近到期',
                'severity': 'medium',
                'description': f'合同剩余{features["contract_days_remaining"]}天'
            })
        
        if features['days_since_last_booking'] > 60:
            risk_factors.append({
                'factor': '长期未预订',
                'severity': 'high',
                'description': f'已有{features["days_since_last_booking"]}天未进行预订'
            })
        
        if features['booking_trend_30d'] < -0.3:
            risk_factors.append({
                'factor': '预订量大幅下降',
                'severity': 'high',
                'description': f'近30天预订量同比下降{round(abs(features["booking_trend_30d"]) * 100, 1)}%'
            })
        elif features['booking_trend_30d'] < -0.1:
            risk_factors.append({
                'factor': '预订量有所下降',
                'severity': 'medium',
                'description': f'近30天预订量同比下降{round(abs(features["booking_trend_30d"]) * 100, 1)}%'
            })
        
        if features['cancellation_rate'] > 20:
            risk_factors.append({
                'factor': '取消率过高',
                'severity': 'medium',
                'description': f'历史取消率为{features["cancellation_rate"]}%'
            })
        
        if not features['auto_renewal']:
            risk_factors.append({
                'factor': '未开启自动续约',
                'severity': 'medium',
                'description': '客户未开启自动续约功能'
            })
        
        if features['customer_rating'] <= 2:
            risk_factors.append({
                'factor': '客户满意度低',
                'severity': 'high',
                'description': f'客户评分为{features["customer_rating"]}星'
            })
        
        return risk_factors
    
    def _generate_recommendations(self, risk_factors, churn_probability):
        recommendations = []
        
        if churn_probability >= 60:
            recommendations.append({
                'action': '紧急联系',
                'priority': 'high',
                'description': '立即安排客户经理与客户联系，了解流失原因'
            })
            recommendations.append({
                'action': '专属优惠',
                'priority': 'high',
                'description': '考虑提供专属续约优惠或价格折扣'
            })
        
        if any(rf['factor'] == '合同即将到期' for rf in risk_factors):
            recommendations.append({
                'action': '续约提醒',
                'priority': 'high',
                'description': '主动联系客户进行续约洽谈，提供续约方案'
            })
        
        if any(rf['factor'] == '长期未预订' for rf in risk_factors):
            recommendations.append({
                'action': '主动回访',
                'priority': 'medium',
                'description': '主动联系客户，了解未预订原因，提供使用建议'
            })
            recommendations.append({
                'action': '定向推荐',
                'priority': 'medium',
                'description': '根据客户历史偏好推送空间推荐和优惠活动'
            })
        
        if any(rf['factor'] == '客户满意度低' for rf in risk_factors):
            recommendations.append({
                'action': '满意度调查',
                'priority': 'high',
                'description': '进行深入的客户满意度调查，了解具体不满点'
            })
            recommendations.append({
                'action': '问题跟进',
                'priority': 'high',
                'description': '针对客户反馈的问题制定改进方案并跟进'
            })
        
        if not recommendations:
            recommendations.append({
                'action': '常规维护',
                'priority': 'low',
                'description': '保持正常的客户关系维护，定期推送活动信息'
            })
        
        return recommendations
    
    def _calculate_engagement_score(self, features):
        score = 50
        
        if features['days_since_last_booking'] < 7:
            score += 20
        elif features['days_since_last_booking'] < 14:
            score += 10
        elif features['days_since_last_booking'] < 30:
            score += 5
        elif features['days_since_last_booking'] > 60:
            score -= 20
        
        if features['booking_trend_30d'] > 0.2:
            score += 15
        elif features['booking_trend_30d'] > 0:
            score += 10
        elif features['booking_trend_30d'] < -0.2:
            score -= 15
        
        if features['interaction_count_30d'] > 3:
            score += 10
        elif features['interaction_count_30d'] > 0:
            score += 5
        
        return min(100, max(0, score))
    
    def _calculate_satisfaction_score(self, features, customer):
        score = 50
        
        rating = customer.rating if customer.rating else 3
        score += (rating - 3) * 10
        
        if features['cancellation_rate'] < 5:
            score += 10
        elif features['cancellation_rate'] < 10:
            score += 5
        elif features['cancellation_rate'] > 20:
            score -= 10
        
        if features['no_show_rate'] < 2:
            score += 5
        elif features['no_show_rate'] > 10:
            score -= 10
        
        if customer.auto_renewal:
            score += 10
        
        return min(100, max(0, score))
    
    def predict_for_customer(self, customer, save_to_db=True):
        result = self.predict_churn_probability(customer)
        
        if save_to_db:
            prediction = ChurnPrediction.objects.create(
                customer=customer,
                prediction_date=date.today(),
                churn_probability=result['churn_probability'],
                contract_end_days=result['contract_end_days'],
                days_since_last_booking=result['days_since_last_booking'],
                booking_trend_30d=result['booking_trend_30d'],
                spending_trend_30d=result['spending_trend_30d'],
                engagement_score=result['engagement_score'],
                satisfaction_score=result['satisfaction_score'],
                top_risk_factors=result['risk_factors'],
                recommended_actions=result['recommended_actions'],
                model_version='rule_based_v1' if not self.model else 'ml_v1'
            )
            result['prediction_id'] = prediction.id
        
        return result
    
    def batch_predict(self, customers=None, save_to_db=True):
        if customers is None:
            customers = Customer.objects.filter(status=Customer.STATUS_ACTIVE)
        
        results = []
        for customer in customers:
            try:
                result = self.predict_for_customer(customer, save_to_db)
                results.append(result)
            except Exception as e:
                print(f"Error predicting churn for customer {customer.id}: {e}")
                continue
        
        return results
    
    def get_churn_statistics(self, tenant=None):
        today = date.today()
        
        queryset = ChurnPrediction.objects.filter(prediction_date=today)
        if tenant:
            queryset = queryset.filter(customer__tenant=tenant)
        
        if not queryset.exists():
            latest = ChurnPrediction.objects.order_by('-prediction_date').first()
            if latest:
                queryset = ChurnPrediction.objects.filter(prediction_date=latest.prediction_date)
                if tenant:
                    queryset = queryset.filter(customer__tenant=tenant)
        
        total = queryset.count()
        if total == 0:
            return {
                'total': 0,
                'by_risk_level': {},
                'avg_churn_probability': 0,
                'high_risk_count': 0
            }
        
        critical = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_CRITICAL).count()
        high = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_HIGH).count()
        medium = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_MEDIUM).count()
        low = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_LOW).count()
        
        avg_probability = queryset.aggregate(avg=Avg('churn_probability'))['avg'] or 0
        
        return {
            'total': total,
            'by_risk_level': {
                'critical': critical,
                'high': high,
                'medium': medium,
                'low': low
            },
            'avg_churn_probability': round(avg_probability, 2),
            'high_risk_count': critical + high
        }


churn_service = ChurnPredictionService()
