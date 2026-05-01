from rest_framework import viewsets, status
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.db.models import Count, Avg, Sum
from django.utils import timezone
from datetime import date, timedelta
from typing import Dict, Any, List
import logging

from .models import (
    DecisionScenario, BayesianNetwork, RLAgent, 
    DecisionRecord, TrainingLog
)
from .serializers import (
    DecisionScenarioSerializer, BayesianNetworkSerializer, RLAgentSerializer,
    DecisionRecordSerializer, TrainingLogSerializer,
    ChurnPredictionRequestSerializer, PricingRecommendationRequestSerializer,
    RetentionActionRequestSerializer, TrainRLRequestSerializer
)
from .services import (
    hybrid_decision_engine,
    get_config, get_feature_extractor,
    utilization_predictor, neural_pricing_engine,
    model_repository, get_model_repository,
    ForecastHorizon, ModelType, ModelStorageFormat
)
from apps.customers.models import Customer
from apps.spaces.models import Space
from apps.bookings.models import Booking

logger = logging.getLogger(__name__)


class DecisionScenarioViewSet(viewsets.ModelViewSet):
    queryset = DecisionScenario.objects.all()
    serializer_class = DecisionScenarioSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        is_active = self.request.query_params.get('is_active')
        if is_active is not None:
            qs = qs.filter(is_active=is_active.lower() == 'true')
        return qs


class BayesianNetworkViewSet(viewsets.ModelViewSet):
    queryset = BayesianNetwork.objects.all()
    serializer_class = BayesianNetworkSerializer
    permission_classes = [IsAuthenticated]


class RLAgentViewSet(viewsets.ModelViewSet):
    queryset = RLAgent.objects.all()
    serializer_class = RLAgentSerializer
    permission_classes = [IsAuthenticated]


class DecisionRecordViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = DecisionRecord.objects.all()
    serializer_class = DecisionRecordSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        reference_id = self.request.query_params.get('reference_id')
        if reference_id:
            qs = qs.filter(reference_id=reference_id)
        scenario = self.request.query_params.get('scenario')
        if scenario:
            qs = qs.filter(scenario__code=scenario)
        return qs


class TrainingLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = TrainingLog.objects.all()
    serializer_class = TrainingLogSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        qs = super().get_queryset()
        status_filter = self.request.query_params.get('status')
        if status_filter:
            qs = qs.filter(status=status_filter)
        return qs


def _customer_to_dict(customer: Customer) -> Dict[str, Any]:
    data = {
        'id': customer.id,
        'contract_days_remaining': customer.get_contract_days_remaining(),
        'latest_booking_date': customer.latest_booking_date,
        'total_bookings': customer.total_bookings,
        'total_spent': float(customer.total_spent) if customer.total_spent else 0.0,
        'avg_monthly_spent': float(customer.avg_monthly_spent) if customer.avg_monthly_spent else 0.0,
        'customer_lifetime_months': customer.get_customer_lifetime_months(),
        'auto_renewal': customer.auto_renewal,
        'rating': customer.rating if customer.rating else 3,
        'created_at': customer.created_at,
        'tenant': {
            'id': customer.tenant.id if customer.tenant else None,
            'name': customer.tenant.name if customer.tenant else None
        } if customer.tenant else None
    }
    
    if customer.profile:
        data['profile'] = {
            'cancellation_rate': float(customer.profile.cancellation_rate),
            'no_show_rate': float(customer.profile.no_show_rate),
            'booking_frequency_per_month': float(customer.profile.booking_frequency_per_month),
            'rfm_score': customer.profile.rfm_score,
            'loyalty_score': float(customer.profile.loyalty_score),
            'interaction_count_30d': customer.profile.interaction_count_30d
        }
    
    return data


def _save_decision_record(
    scenario_code: str,
    scenario_name: str,
    scenario_type: str,
    engine_type: str,
    features: Dict[str, Any],
    decision: Dict[str, Any],
    confidence: float,
    explanation: str,
    alternatives: list,
    risk_assessment: Dict[str, Any],
    reference_id: str,
    reference_type: str,
    user,
    tenant
) -> DecisionRecord:
    try:
        scenario = DecisionScenario.objects.get(code=scenario_code)
    except DecisionScenario.DoesNotExist:
        scenario = DecisionScenario.objects.create(
            name=scenario_name,
            code=scenario_code,
            scenario_type=scenario_type,
            engine_type=engine_type
        )
    
    return DecisionRecord.objects.create(
        scenario=scenario,
        engine_type=engine_type,
        input_features=features,
        decision_output=decision,
        confidence=confidence,
        explanation=explanation,
        alternative_decisions=alternatives,
        risk_assessment=risk_assessment,
        reference_id=str(reference_id),
        reference_type=reference_type,
        made_by=user if user and user.is_authenticated else None,
        tenant=tenant
    )


@api_view(['POST'])
def predict_churn(request):
    serializer = ChurnPredictionRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    customer_id = serializer.validated_data['customer_id']
    use_hybrid = serializer.validated_data.get('use_hybrid', True)
    
    try:
        customer = Customer.objects.get(id=customer_id)
    except Customer.DoesNotExist:
        return Response(
            {'error': f'Customer with id {customer_id} not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    customer_dict = _customer_to_dict(customer)
    
    feature_extractor = get_feature_extractor()
    features = feature_extractor.extract_from_dict(customer_dict)
    
    result = hybrid_decision_engine.predict_churn(features, use_hybrid=use_hybrid)
    
    _save_decision_record(
        scenario_code='churn_prediction',
        scenario_name='客户流失预测',
        scenario_type=DecisionScenario.SCENARIO_CUSTOMER_RETENTION,
        engine_type=result.get('engine_type', 'hybrid'),
        features=features,
        decision={
            'churn_probability': result['churn_probability'],
            'risk_level': result['risk_level'],
            'recommended_action': _get_recommended_action(result['risk_level'])
        },
        confidence=result.get('confidence', 0.5),
        explanation=_generate_churn_explanation(result, features),
        alternatives=_generate_churn_alternatives(result, features),
        risk_assessment={
            'risk_level': result['risk_level'],
            'risk_probabilities': result.get('risk_probabilities', {}),
            'evidence': result.get('evidence', {})
        },
        reference_id=customer_id,
        reference_type='customer',
        user=request.user,
        tenant=customer.tenant
    )
    
    return Response({
        'scenario': 'churn_prediction',
        'engine_type': result.get('engine_type', 'hybrid'),
        'decision': {
            'churn_probability': result['churn_probability'],
            'risk_level': result['risk_level'],
            'recommended_action': _get_recommended_action(result['risk_level'])
        },
        'confidence': result.get('confidence', 0.5),
        'explanation': _generate_churn_explanation(result, features),
        'alternatives': _generate_churn_alternatives(result, features),
        'risk_assessment': {
            'risk_level': result['risk_level'],
            'risk_probabilities': result.get('risk_probabilities', {}),
            'evidence': result.get('evidence', {})
        }
    })


@api_view(['POST'])
def recommend_pricing(request):
    serializer = PricingRecommendationRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    customer_id = serializer.validated_data['customer_id']
    
    try:
        customer = Customer.objects.get(id=customer_id)
    except Customer.DoesNotExist:
        return Response(
            {'error': f'Customer with id {customer_id} not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    customer_dict = _customer_to_dict(customer)
    
    feature_extractor = get_feature_extractor()
    features = feature_extractor.extract_from_dict(customer_dict)
    
    features['contract_days_remaining'] = serializer.validated_data.get(
        'contract_days_remaining', 
        features.get('contract_days_remaining', 180)
    )
    features['churn_probability'] = serializer.validated_data.get(
        'churn_probability',
        features.get('churn_probability', 30.0)
    )
    features['customer_value_score'] = serializer.validated_data.get(
        'customer_value_score',
        features.get('customer_value_score', 0.5)
    )
    
    result = hybrid_decision_engine.recommend_pricing(features)
    
    _save_decision_record(
        scenario_code='pricing_recommendation',
        scenario_name='定价策略推荐',
        scenario_type=DecisionScenario.SCENARIO_PRICING,
        engine_type=result.get('engine_type', 'dqn'),
        features=features,
        decision={
            'recommended_discount': result['recommended_discount'],
            'recommended_label': result['recommended_label'],
            'estimated_renewal_probability': result['estimated_renewal_probability']
        },
        confidence=0.7,
        explanation=_generate_pricing_explanation(result, features),
        alternatives=result.get('all_recommendations', [])[1:5],
        risk_assessment={
            'discount_applied': result['recommended_discount'],
            'renewal_probability': result['estimated_renewal_probability']
        },
        reference_id=customer_id,
        reference_type='customer',
        user=request.user,
        tenant=customer.tenant
    )
    
    return Response({
        'scenario': 'pricing_recommendation',
        'engine_type': result.get('engine_type', 'dqn'),
        'decision': {
            'recommended_discount': result['recommended_discount'],
            'recommended_label': result['recommended_label'],
            'estimated_renewal_probability': result['estimated_renewal_probability']
        },
        'confidence': 0.7,
        'explanation': _generate_pricing_explanation(result, features),
        'alternatives': result.get('all_recommendations', [])[1:5],
        'risk_assessment': {
            'discount_applied': result['recommended_discount'],
            'renewal_probability': result['estimated_renewal_probability']
        }
    })


@api_view(['POST'])
def recommend_retention_actions(request):
    serializer = RetentionActionRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    customer_id = serializer.validated_data['customer_id']
    churn_probability = serializer.validated_data.get('churn_probability')
    
    try:
        customer = Customer.objects.get(id=customer_id)
    except Customer.DoesNotExist:
        return Response(
            {'error': f'Customer with id {customer_id} not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    customer_dict = _customer_to_dict(customer)
    
    feature_extractor = get_feature_extractor()
    features = feature_extractor.extract_from_dict(customer_dict)
    
    result = hybrid_decision_engine.recommend_retention_actions(
        features, churn_probability=churn_probability
    )
    
    best_action = result.get('action_details', {}) if result.get('action_details') else (
        result.get('all_actions', [{}])[0] if result.get('all_actions') else {}
    )
    
    _save_decision_record(
        scenario_code='retention_recommendation',
        scenario_name='客户挽留策略推荐',
        scenario_type=DecisionScenario.SCENARIO_CUSTOMER_RETENTION,
        engine_type='rule_based',
        features=features,
        decision={
            'recommended_action': result.get('recommended_action', '常规维护'),
            'action_details': best_action,
            'churn_probability': result.get('churn_probability', 0)
        },
        confidence=_calculate_retention_confidence(result.get('churn_probability', 0), features),
        explanation=_generate_retention_explanation(result, features),
        alternatives=result.get('all_actions', [])[1:5],
        risk_assessment={
            'churn_probability': result.get('churn_probability', 0),
            'no_action_churn_risk': min(95, result.get('churn_probability', 0) * 1.2)
        },
        reference_id=customer_id,
        reference_type='customer',
        user=request.user,
        tenant=customer.tenant
    )
    
    return Response({
        'scenario': 'retention_recommendation',
        'engine_type': 'rule_based',
        'decision': {
            'recommended_action': result.get('recommended_action', '常规维护'),
            'action_details': best_action,
            'churn_probability': result.get('churn_probability', 0)
        },
        'confidence': _calculate_retention_confidence(result.get('churn_probability', 0), features),
        'explanation': _generate_retention_explanation(result, features),
        'alternatives': result.get('all_actions', [])[1:5],
        'risk_assessment': {
            'churn_probability': result.get('churn_probability', 0),
            'no_action_churn_risk': min(95, result.get('churn_probability', 0) * 1.2)
        }
    })


@api_view(['POST'])
def train_rl_agents(request):
    serializer = TrainRLRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    n_episodes = serializer.validated_data.get('n_episodes', 1000)
    
    try:
        scenario = DecisionScenario.objects.get(code='pricing_recommendation')
    except DecisionScenario.DoesNotExist:
        scenario = DecisionScenario.objects.create(
            name='定价策略推荐',
            code='pricing_recommendation',
            scenario_type=DecisionScenario.SCENARIO_PRICING,
            engine_type=DecisionScenario.ENGINE_RL
        )
    
    training_log = TrainingLog.objects.create(
        log_type=TrainingLog.LOG_TYPE_RL,
        scenario=scenario,
        status=TrainingLog.STATUS_RUNNING,
        epochs=n_episodes,
        current_epoch=0
    )
    
    try:
        metrics = hybrid_decision_engine.train_pricing_agent(n_episodes=n_episodes, verbose=False)
        
        hybrid_decision_engine.save_models()
        
        training_log.status = TrainingLog.STATUS_COMPLETED
        training_log.metrics = metrics
        training_log.current_epoch = n_episodes
        training_log.completed_at = timezone.now()
        training_log.save()
        
        return Response({
            'status': 'success',
            'message': f'RL agent trained successfully with {n_episodes} episodes',
            'metrics': metrics,
            'training_log_id': training_log.id
        })
        
    except Exception as e:
        training_log.status = TrainingLog.STATUS_FAILED
        training_log.error_message = str(e)
        training_log.save()
        
        return Response(
            {'error': f'Training failed: {str(e)}'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def engine_status(request):
    config = get_config()
    repo = get_model_repository()
    
    model_stats = repo.get_statistics()
    
    return Response({
        'bayesian_network': {
            'status': 'ready',
            'loaded_networks': ['churn_prediction']
        },
        'reinforcement_learning': {
            'status': 'ready',
            'algorithms': ['dqn'],
            'total_steps': hybrid_decision_engine.pricing_engine._dqn_agent.total_steps
        },
        'utilization_prediction': {
            'status': 'ready' if utilization_predictor._is_trained else 'not_trained',
            'device': str(utilization_predictor._device)
        },
        'dynamic_pricing': {
            'status': 'ready' if neural_pricing_engine._is_trained else 'not_trained',
            'device': str(neural_pricing_engine._device)
        },
        'model_repository': model_stats,
        'configuration': {
            'churn_hybrid_weights': config.get('churn_prediction.hybrid_weights', {}),
            'pricing_discount_levels': config.get('pricing.discount_levels', []),
            'risk_thresholds': config.get('churn_prediction.risk_thresholds', {})
        }
    })


@api_view(['GET'])
def decision_statistics(request):
    today = date.today()
    
    total_decisions = DecisionRecord.objects.count()
    today_decisions = DecisionRecord.objects.filter(created_at__date=today).count()
    
    by_engine = DecisionRecord.objects.values('engine_type').annotate(
        count=Count('id')
    )
    
    by_outcome = DecisionRecord.objects.values('outcome').annotate(
        count=Count('id')
    )
    
    avg_confidence = DecisionRecord.objects.aggregate(
        avg=Avg('confidence')
    )['avg'] or 0
    
    return Response({
        'total_decisions': total_decisions,
        'today_decisions': today_decisions,
        'by_engine': list(by_engine),
        'by_outcome': list(by_outcome),
        'average_confidence': round(avg_confidence * 100, 2)
    })


@api_view(['GET'])
def get_configuration(request):
    config = get_config()
    return Response(config.get_all())


@api_view(['POST'])
def update_configuration(request):
    config = get_config()
    
    for key, value in request.data.items():
        config.set(key, value)
    
    return Response({'status': 'success', 'message': 'Configuration updated'})


@api_view(['POST'])
def predict_space_utilization(request):
    """预测工位利用率"""
    space_id = request.data.get('space_id')
    days_ahead = request.data.get('days_ahead', 7)
    historical_data = request.data.get('historical_data', {})
    
    if not space_id:
        return Response(
            {'error': 'space_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        space = Space.objects.get(id=space_id)
    except Space.DoesNotExist:
        return Response(
            {'error': f'Space with id {space_id} not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    try:
        forecast = utilization_predictor.predict(
            space_id=space_id,
            features={
                'start_date': timezone.now(),
                'historical_data': historical_data
            },
            horizon=ForecastHorizon.DAILY,
            days_ahead=days_ahead
        )
        
        forecast_data = [
            {
                'date': f.forecast_date,
                'utilization_rate': f.utilization_rate,
                'confidence': f.confidence,
                'trend': f.trend,
                'seasonality': f.seasonality,
                'features': f.features
            }
            for f in forecast
        ]
        
        return Response({
            'status': 'success',
            'space_id': space_id,
            'space_name': space.name,
            'forecast_days': days_ahead,
            'forecast': forecast_data
        })
        
    except Exception as e:
        logger.error(f"Error predicting utilization: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
def optimize_space_pricing(request):
    """优化工位定价"""
    space_id = request.data.get('space_id')
    base_rate = request.data.get('base_rate')
    features = request.data.get('features', {})
    booking_type = request.data.get('booking_type', 'hourly')
    constraints = request.data.get('constraints', {})
    
    if not space_id:
        return Response(
            {'error': 'space_id is required'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        space = Space.objects.get(id=space_id)
    except Space.DoesNotExist:
        return Response(
            {'error': f'Space with id {space_id} not found'},
            status=status.HTTP_404_NOT_FOUND
        )
    
    if base_rate is None:
        if booking_type == 'hourly':
            base_rate = float(space.hourly_rate) if space.hourly_rate else 50.0
        elif booking_type == 'daily':
            base_rate = float(space.daily_rate) if space.daily_rate else 300.0
        else:
            base_rate = float(space.monthly_rate) if space.monthly_rate else 5000.0
    
    try:
        if constraints.get('optimize_all', False):
            recommendations = neural_pricing_engine.optimize(
                space_id=space_id,
                features=features,
                constraints={
                    'base_rate': base_rate,
                    'min_discount': constraints.get('min_discount', 0.0),
                    'max_discount': constraints.get('max_discount', 0.5),
                    'booking_type': booking_type
                }
            )
            
            return Response({
                'status': 'success',
                'space_id': space_id,
                'space_name': space.name,
                'base_rate': base_rate,
                'recommendations': [
                    {
                        'recommended_rate': r.recommended_rate,
                        'discount_percentage': r.discount_percentage,
                        'expected_occupancy': r.expected_occupancy,
                        'expected_revenue': r.expected_revenue,
                        'strategy': r.strategy,
                        'reasoning': r.reasoning,
                        'confidence': r.confidence
                    }
                    for r in recommendations
                ]
            })
        else:
            recommendation = neural_pricing_engine.recommend_price(
                space_id=space_id,
                features=features,
                base_rate=base_rate,
                booking_type=booking_type
            )
            
            return Response({
                'status': 'success',
                'space_id': space_id,
                'space_name': space.name,
                'base_rate': base_rate,
                'booking_type': booking_type,
                'recommendation': {
                    'recommended_rate': recommendation.recommended_rate,
                    'discount_percentage': recommendation.discount_percentage,
                    'expected_occupancy': recommendation.expected_occupancy,
                    'expected_revenue': recommendation.expected_revenue,
                    'strategy': recommendation.strategy,
                    'reasoning': recommendation.reasoning,
                    'confidence': recommendation.confidence
                }
            })
            
    except Exception as e:
        logger.error(f"Error optimizing pricing: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def list_models(request):
    """列出所有模型"""
    model_type = request.query_params.get('model_type')
    model_name = request.query_params.get('model_name')
    status_filter = request.query_params.get('status')
    
    try:
        models = model_repository.list_models(
            model_type=model_type,
            model_name=model_name,
            status=status_filter
        )
        
        return Response({
            'status': 'success',
            'models': models,
            'total': len(models)
        })
        
    except Exception as e:
        logger.error(f"Error listing models: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_model_info(request, model_id):
    """获取模型详细信息"""
    try:
        model_info = model_repository.get_model_info(model_id)
        
        if not model_info:
            return Response(
                {'error': f'Model with id {model_id} not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        
        return Response({
            'status': 'success',
            'model_info': model_info
        })
        
    except Exception as e:
        logger.error(f"Error getting model info: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
def archive_model(request, model_id):
    """归档模型"""
    try:
        success = model_repository.archive_model(model_id)
        
        if success:
            return Response({
                'status': 'success',
                'message': f'Model {model_id} archived successfully'
            })
        else:
            return Response(
                {'error': f'Model with id {model_id} not found'},
                status=status.HTTP_404_NOT_FOUND
            )
            
    except Exception as e:
        logger.error(f"Error archiving model: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['DELETE'])
def delete_model(request, model_id):
    """删除模型"""
    try:
        success = model_repository.delete_model(model_id)
        
        if success:
            return Response({
                'status': 'success',
                'message': f'Model {model_id} deleted successfully'
            })
        else:
            return Response(
                {'error': f'Model with id {model_id} not found'},
                status=status.HTTP_404_NOT_FOUND
            )
            
    except Exception as e:
        logger.error(f"Error deleting model: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['GET'])
def get_latest_model(request, model_name):
    """获取最新版本的模型"""
    try:
        latest_model = model_repository.get_latest_version(model_name)
        
        if latest_model:
            return Response({
                'status': 'success',
                'model': latest_model.to_dict()
            })
        else:
            return Response(
                {'error': f'No model found with name {model_name}'},
                status=status.HTTP_404_NOT_FOUND
            )
            
    except Exception as e:
        logger.error(f"Error getting latest model: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


@api_view(['POST'])
def trigger_task(request):
    """触发异步任务"""
    from .tasks import (
        update_utilization_models,
        retrain_pricing_models,
        generate_daily_reports,
        check_model_degradation,
        train_and_evolve_models
    )
    
    task_name = request.data.get('task_name')
    task_params = request.data.get('params', {})
    
    task_map = {
        'update_utilization_models': update_utilization_models,
        'retrain_pricing_models': retrain_pricing_models,
        'generate_daily_reports': generate_daily_reports,
        'check_model_degradation': check_model_degradation,
        'train_and_evolve_models': train_and_evolve_models
    }
    
    if task_name not in task_map:
        return Response(
            {'error': f'Unknown task: {task_name}. Available tasks: {list(task_map.keys())}'},
            status=status.HTTP_400_BAD_REQUEST
        )
    
    try:
        task = task_map[task_name].delay(**task_params)
        
        return Response({
            'status': 'queued',
            'task_id': task.id,
            'task_name': task_name,
            'message': f'Task {task_name} has been queued'
        })
        
    except Exception as e:
        logger.error(f"Error triggering task: {e}")
        return Response(
            {'error': str(e)},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )


def _get_recommended_action(risk_level: str) -> str:
    actions = {
        'critical': '紧急挽留',
        'high': '主动联系',
        'medium': '定期维护',
        'low': '常规维护'
    }
    return actions.get(risk_level, '常规维护')


def _generate_churn_explanation(result: Dict[str, Any], features: Dict[str, Any]) -> str:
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


def _generate_churn_alternatives(result: Dict[str, Any], features: Dict[str, Any]) -> list:
    alternatives = []
    probs = result.get('risk_probabilities', {})
    current_level = result['risk_level']
    
    risk_order = ['critical', 'high', 'medium', 'low']
    
    for risk in risk_order:
        if risk != current_level:
            prob = probs.get(risk, 0)
            if prob > 5:
                alternatives.append({
                    'risk_level': risk,
                    'probability': prob,
                    'action': _get_recommended_action(risk)
                })
    
    return alternatives


def _generate_pricing_explanation(result: Dict[str, Any], features: Dict[str, Any]) -> str:
    discount = result['recommended_discount']
    label = result['recommended_label']
    renewal_prob = result['estimated_renewal_probability']
    
    explanations = []
    
    explanations.append(f"推荐{label}。")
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


def _generate_retention_explanation(result: Dict[str, Any], features: Dict[str, Any]) -> str:
    churn_probability = result.get('churn_probability', 0)
    recommended_action = result.get('recommended_action', '常规维护')
    
    explanations = []
    
    explanations.append(f"客户当前流失概率为 {churn_probability:.1f}%。")
    
    if churn_probability >= 70:
        explanations.append("流失风险极高，建议立即采取紧急挽留措施。")
    elif churn_probability >= 50:
        explanations.append("流失风险较高，建议主动联系客户了解情况。")
    elif churn_probability >= 30:
        explanations.append("存在一定流失风险，建议加强客户关系维护。")
    else:
        explanations.append("流失风险较低，建议保持常规维护。")
    
    explanations.append(f"推荐优先采取的措施：{recommended_action}。")
    
    return "".join(explanations)


def _calculate_retention_confidence(churn_probability: float, features: Dict[str, Any]) -> float:
    confidence = 0.6
    
    if churn_probability >= 70 or churn_probability <= 20:
        confidence += 0.1
    if features.get('rfm_score'):
        confidence += 0.05
    if features.get('total_bookings', 0) > 5:
        confidence += 0.05
    if features.get('customer_rating', 3) != 3:
        confidence += 0.05
    
    return min(0.95, max(0.5, confidence))
