from rest_framework import viewsets, status, generics
from rest_framework.decorators import action, api_view
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAdminUser
from django.shortcuts import get_object_or_404
from django.utils import timezone
from datetime import date

from .models import (
    DecisionScenario, BayesianNetwork, RLAgent, 
    DecisionRecord, TrainingLog
)
from .serializers import (
    DecisionScenarioSerializer, BayesianNetworkSerializer, RLAgentSerializer,
    DecisionRecordSerializer, TrainingLogSerializer,
    ChurnPredictionRequestSerializer, PricingRecommendationRequestSerializer,
    RetentionActionRequestSerializer, TrainRLRequestSerializer,
    DecisionResponseSerializer
)
from .services.decision_engine import hybrid_decision_engine
from apps.customers.models import Customer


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
    
    @action(detail=True, methods=['post'])
    def train(self, request, pk=None):
        network = self.get_object()
        return Response({'status': 'training_started', 'network_id': network.id})


class RLAgentViewSet(viewsets.ModelViewSet):
    queryset = RLAgent.objects.all()
    serializer_class = RLAgentSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=True, methods=['post'])
    def train(self, request, pk=None):
        agent = self.get_object()
        return Response({'status': 'training_started', 'agent_id': agent.id})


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
    
    result = hybrid_decision_engine.predict_churn(customer, use_hybrid=use_hybrid)
    
    try:
        scenario = DecisionScenario.objects.get(code='churn_prediction')
    except DecisionScenario.DoesNotExist:
        scenario = DecisionScenario.objects.create(
            name='客户流失预测',
            code='churn_prediction',
            scenario_type=DecisionScenario.SCENARIO_CUSTOMER_RETENTION,
            engine_type=DecisionScenario.ENGINE_HYBRID
        )
    
    DecisionRecord.objects.create(
        scenario=scenario,
        engine_type=result.engine_type,
        input_features=result.metadata.get('features', {}),
        decision_output=result.decision,
        confidence=result.confidence,
        explanation=result.explanation,
        alternative_decisions=result.alternatives,
        risk_assessment=result.risk_assessment,
        reference_id=str(customer_id),
        reference_type='customer',
        made_by=request.user if request.user.is_authenticated else None,
        tenant=customer.tenant
    )
    
    response_data = {
        'scenario': result.scenario,
        'engine_type': result.engine_type,
        'decision': result.decision,
        'confidence': result.confidence,
        'explanation': result.explanation,
        'alternatives': result.alternatives,
        'risk_assessment': result.risk_assessment
    }
    
    return Response(response_data)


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
    
    features = {
        'contract_days_remaining': serializer.validated_data.get('contract_days_remaining', 180),
        'churn_probability': serializer.validated_data.get('churn_probability', 30.0),
        'customer_value_score': serializer.validated_data.get('customer_value_score', 0.5)
    }
    
    result = hybrid_decision_engine.recommend_pricing(customer, features=features)
    
    try:
        scenario = DecisionScenario.objects.get(code='pricing_recommendation')
    except DecisionScenario.DoesNotExist:
        scenario = DecisionScenario.objects.create(
            name='定价策略推荐',
            code='pricing_recommendation',
            scenario_type=DecisionScenario.SCENARIO_PRICING,
            engine_type=DecisionScenario.ENGINE_RL
        )
    
    DecisionRecord.objects.create(
        scenario=scenario,
        engine_type=result.engine_type,
        input_features=features,
        decision_output=result.decision,
        confidence=result.confidence,
        explanation=result.explanation,
        alternative_decisions=result.alternatives,
        risk_assessment=result.risk_assessment,
        reference_id=str(customer_id),
        reference_type='customer',
        made_by=request.user if request.user.is_authenticated else None,
        tenant=customer.tenant
    )
    
    response_data = {
        'scenario': result.scenario,
        'engine_type': result.engine_type,
        'decision': result.decision,
        'confidence': result.confidence,
        'explanation': result.explanation,
        'alternatives': result.alternatives,
        'risk_assessment': result.risk_assessment
    }
    
    return Response(response_data)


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
    
    result = hybrid_decision_engine.recommend_retention_actions(
        customer, churn_probability=churn_probability
    )
    
    try:
        scenario = DecisionScenario.objects.get(code='retention_recommendation')
    except DecisionScenario.DoesNotExist:
        scenario = DecisionScenario.objects.create(
            name='客户挽留策略推荐',
            code='retention_recommendation',
            scenario_type=DecisionScenario.SCENARIO_CUSTOMER_RETENTION,
            engine_type=DecisionScenario.ENGINE_HYBRID
        )
    
    DecisionRecord.objects.create(
        scenario=scenario,
        engine_type=result.engine_type,
        input_features=result.metadata.get('features', {}),
        decision_output=result.decision,
        confidence=result.confidence,
        explanation=result.explanation,
        alternative_decisions=result.alternatives,
        risk_assessment=result.risk_assessment,
        reference_id=str(customer_id),
        reference_type='customer',
        made_by=request.user if request.user.is_authenticated else None,
        tenant=customer.tenant
    )
    
    response_data = {
        'scenario': result.scenario,
        'engine_type': result.engine_type,
        'decision': result.decision,
        'confidence': result.confidence,
        'explanation': result.explanation,
        'alternatives': result.alternatives,
        'risk_assessment': result.risk_assessment
    }
    
    return Response(response_data)


@api_view(['POST'])
def train_rl_agents(request):
    serializer = TrainRLRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    
    n_episodes = serializer.validated_data.get('n_episodes', 1000)
    algorithm = serializer.validated_data.get('algorithm', 'both')
    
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
        metrics = {}
        
        if algorithm in ['dqn', 'both']:
            dqn_metrics = hybrid_decision_engine.rl_engine.train_dqn(n_episodes=n_episodes, verbose=False)
            metrics['dqn'] = dqn_metrics
        
        if algorithm in ['ppo', 'both']:
            ppo_metrics = hybrid_decision_engine.rl_engine.train_ppo(n_episodes=n_episodes, verbose=False)
            metrics['ppo'] = ppo_metrics
        
        hybrid_decision_engine.rl_engine.save_models(hybrid_decision_engine.model_path)
        
        training_log.status = TrainingLog.STATUS_COMPLETED
        training_log.metrics = metrics
        training_log.current_epoch = n_episodes
        training_log.completed_at = timezone.now()
        training_log.save()
        
        return Response({
            'status': 'success',
            'message': f'RL agents trained successfully with {n_episodes} episodes',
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
    return Response({
        'bayesian_network': {
            'status': 'ready',
            'loaded_networks': ['churn_prediction']
        },
        'reinforcement_learning': {
            'status': 'ready',
            'algorithms': ['dqn', 'ppo'],
            'total_episodes': hybrid_decision_engine.rl_engine.dqn_agent.total_steps
        },
        'hybrid_engine': {
            'status': 'ready',
            'model_path': hybrid_decision_engine.model_path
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
