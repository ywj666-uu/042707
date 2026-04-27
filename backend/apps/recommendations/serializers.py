from rest_framework import serializers
from .models import UserPreference, SpaceRating, Recommendation, UserSimilarity, SpaceSimilarity, RecommendationFeedback
from apps.spaces.serializers import SpaceSerializer
from apps.customers.serializers import CustomerSerializer


class UserPreferenceSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    
    class Meta:
        model = UserPreference
        fields = [
            'id', 'tenant', 'customer', 'customer_name',
            'preferred_space_types', 'preferred_sites', 'preferred_amenities',
            'preferred_hourly_rate_min', 'preferred_hourly_rate_max',
            'preferred_daily_rate_min', 'preferred_daily_rate_max',
            'preferred_monthly_rate_min', 'preferred_monthly_rate_max',
            'preferred_capacity_min', 'preferred_capacity_max', 'preferred_floors',
            'preferred_booking_days', 'preferred_booking_times',
            'booking_frequency', 'avg_booking_duration_hours', 'avg_booking_advance_days',
            'space_type_scores', 'site_scores', 'amenity_scores',
            'explicit_preferences', 'last_updated', 'created_at'
        ]
        read_only_fields = ['id', 'last_updated', 'created_at']


class SpaceRatingSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    
    class Meta:
        model = SpaceRating
        fields = [
            'id', 'tenant', 'customer', 'customer_name', 'space', 'space_name', 'booking',
            'rating', 'cleanliness_rating', 'comfort_rating', 'service_rating', 'value_rating',
            'comment', 'tags', 'images',
            'is_anonymous', 'is_verified', 'is_helpful', 'helpful_count',
            'reply', 'reply_at', 'rated_at',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'is_verified', 'helpful_count', 'reply', 'reply_at', 'rated_at', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['is_verified'] = True
        return super().create(validated_data)


class RecommendationSerializer(serializers.ModelSerializer):
    recommendation_type_display = serializers.CharField(source='get_recommendation_type_display', read_only=True)
    scenario_display = serializers.CharField(source='get_scenario_display', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True, allow_null=True)
    space_detail = SpaceSerializer(source='space', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    
    class Meta:
        model = Recommendation
        fields = [
            'id', 'tenant', 'customer', 'customer_name', 'space', 'space_detail', 'space_name',
            'recommendation_type', 'recommendation_type_display',
            'scenario', 'scenario_display',
            'score', 'rank', 'reason', 'factors',
            'was_clicked', 'was_booked', 'click_count',
            'recommendation_date', 'expires_at', 'created_at'
        ]
        read_only_fields = ['id', 'score', 'rank', 'was_clicked', 'was_booked', 'click_count', 'created_at']


class UserSimilaritySerializer(serializers.ModelSerializer):
    customer1_name = serializers.CharField(source='customer1.name', read_only=True)
    customer2_name = serializers.CharField(source='customer2.name', read_only=True)
    
    class Meta:
        model = UserSimilarity
        fields = [
            'id', 'tenant', 'customer1', 'customer1_name', 'customer2', 'customer2_name',
            'similarity_score', 'cosine_similarity', 'pearson_correlation', 'jaccard_similarity',
            'common_spaces', 'common_space_types', 'common_amenities',
            'calculated_at'
        ]
        read_only_fields = ['id', 'calculated_at']


class SpaceSimilaritySerializer(serializers.ModelSerializer):
    space1_name = serializers.CharField(source='space1.name', read_only=True)
    space2_name = serializers.CharField(source='space2.name', read_only=True)
    
    class Meta:
        model = SpaceSimilarity
        fields = [
            'id', 'tenant', 'space1', 'space1_name', 'space2', 'space2_name',
            'similarity_score', 'content_similarity', 'collaborative_similarity',
            'space_type_match', 'site_match', 'price_similarity',
            'amenity_overlap', 'capacity_similarity',
            'common_booking_customers',
            'calculated_at'
        ]
        read_only_fields = ['id', 'calculated_at']


class RecommendationFeedbackSerializer(serializers.ModelSerializer):
    feedback_type_display = serializers.CharField(source='get_feedback_type_display', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    
    class Meta:
        model = RecommendationFeedback
        fields = [
            'id', 'tenant', 'customer', 'customer_name', 'space', 'space_name', 'recommendation',
            'feedback_type', 'feedback_type_display', 'feedback_value',
            'comment', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']
    
    def create(self, validated_data):
        if 'feedback_value' not in validated_data or validated_data['feedback_value'] == 0:
            feedback_type = validated_data.get('feedback_type')
            if feedback_type == RecommendationFeedback.FEEDBACK_TYPE_CLICK:
                validated_data['feedback_value'] = 0.5
            elif feedback_type == RecommendationFeedback.FEEDBACK_TYPE_BOOK:
                validated_data['feedback_value'] = 1.0
            elif feedback_type == RecommendationFeedback.FEEDBACK_TYPE_LIKE:
                validated_data['feedback_value'] = 0.8
            elif feedback_type == RecommendationFeedback.FEEDBACK_TYPE_DISLIKE:
                validated_data['feedback_value'] = -0.5
            elif feedback_type == RecommendationFeedback.FEEDBACK_TYPE_SKIP:
                validated_data['feedback_value'] = 0.0
        
        return super().create(validated_data)


class RecommendationRequestSerializer(serializers.Serializer):
    customer_id = serializers.IntegerField(required=False)
    space_id = serializers.IntegerField(required=False)
    count = serializers.IntegerField(default=10, min_value=1, max_value=50)
    scenario = serializers.ChoiceField(choices=Recommendation.RECOMMENDATION_SCENARIO_CHOICES, default=Recommendation.RECOMMENDATION_SCENARIO_PERSONAL)
    recommendation_type = serializers.ChoiceField(choices=Recommendation.RECOMMENDATION_TYPE_CHOICES, required=False)
    space_type = serializers.CharField(required=False)
    site_id = serializers.IntegerField(required=False)
    min_capacity = serializers.IntegerField(required=False, min_value=1)
    max_capacity = serializers.IntegerField(required=False)
    start_time = serializers.DateTimeField(required=False)
    end_time = serializers.DateTimeField(required=False)


class SimilarSpaceRequestSerializer(serializers.Serializer):
    space_id = serializers.IntegerField(required=True)
    count = serializers.IntegerField(default=5, min_value=1, max_value=20)
    include_content_similarity = serializers.BooleanField(default=True)
    include_collaborative_similarity = serializers.BooleanField(default=True)
