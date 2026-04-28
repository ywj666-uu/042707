from rest_framework import serializers
from .models import (
    DecisionScenario, BayesianNetwork, RLAgent, 
    DecisionRecord, TrainingLog
)


class DecisionScenarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = DecisionScenario
        fields = [
            'id', 'name', 'code', 'scenario_type', 'engine_type',
            'description', 'is_active', 'config', 'feature_schema',
            'action_schema', 'reward_schema', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class BayesianNetworkSerializer(serializers.ModelSerializer):
    scenario_name = serializers.CharField(source='scenario.name', read_only=True)
    
    class Meta:
        model = BayesianNetwork
        fields = [
            'id', 'name', 'code', 'scenario', 'scenario_name',
            'nodes_definition', 'edges_definition', 'cpds_definition',
            'status', 'training_data_size', 'last_trained_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class RLAgentSerializer(serializers.ModelSerializer):
    scenario_name = serializers.CharField(source='scenario.name', read_only=True)
    
    class Meta:
        model = RLAgent
        fields = [
            'id', 'name', 'code', 'scenario', 'scenario_name',
            'algorithm', 'config', 'status', 'total_episodes',
            'total_timesteps', 'best_reward', 'last_training_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class DecisionRecordSerializer(serializers.ModelSerializer):
    scenario_name = serializers.CharField(source='scenario.name', read_only=True)
    made_by_username = serializers.CharField(source='made_by.username', read_only=True)
    
    class Meta:
        model = DecisionRecord
        fields = [
            'id', 'scenario', 'scenario_name', 'engine_type',
            'input_features', 'decision_output', 'confidence',
            'explanation', 'alternative_decisions', 'risk_assessment',
            'outcome', 'actual_reward', 'feedback',
            'reference_id', 'reference_type', 'made_by', 'made_by_username',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class TrainingLogSerializer(serializers.ModelSerializer):
    scenario_name = serializers.CharField(source='scenario.name', read_only=True)
    bayesian_network_name = serializers.CharField(source='bayesian_network.name', read_only=True, default=None)
    rl_agent_name = serializers.CharField(source='rl_agent.name', read_only=True, default=None)
    
    class Meta:
        model = TrainingLog
        fields = [
            'id', 'log_type', 'scenario', 'scenario_name',
            'bayesian_network', 'bayesian_network_name',
            'rl_agent', 'rl_agent_name',
            'status', 'progress', 'metrics', 'epochs', 'current_epoch',
            'error_message', 'started_at', 'completed_at'
        ]
        read_only_fields = ['id', 'started_at', 'completed_at']


class ChurnPredictionRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=True)
    use_hybrid = serializers.BooleanField(required=False, default=True)


class PricingRecommendationRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=True)
    contract_days_remaining = serializers.IntegerField(required=False, default=180)
    churn_probability = serializers.FloatField(required=False, default=30.0)
    customer_value_score = serializers.FloatField(required=False, default=0.5)


class RetentionActionRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=True)
    churn_probability = serializers.FloatField(required=False, default=None)


class TrainRLRequestSerializer(serializers.Serializer):
    n_episodes = serializers.IntegerField(required=False, default=1000)
    algorithm = serializers.ChoiceField(choices=['dqn', 'ppo', 'both'], required=False, default='both')


class DecisionResponseSerializer(serializers.Serializer):
    scenario = serializers.CharField()
    engine_type = serializers.CharField()
    decision = serializers.DictField()
    confidence = serializers.FloatField()
    explanation = serializers.CharField()
    alternatives = serializers.ListField(child=serializers.DictField())
    risk_assessment = serializers.DictField()
    metadata = serializers.DictField()
