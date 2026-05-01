from rest_framework import serializers
from .models import Customer, CustomerProfile, ChurnPrediction, CustomerInteraction


class CustomerProfileSerializer(serializers.ModelSerializer):
    segment_display = serializers.CharField(source='get_segment_display', read_only=True)
    
    class Meta:
        model = CustomerProfile
        fields = [
            'id', 'customer', 'segment', 'segment_display', 'rfm_score', 'loyalty_score',
            'preferred_space_types', 'preferred_sites', 'preferred_timings',
            'avg_booking_duration_hours', 'avg_booking_advance_days',
            'booking_frequency_per_month', 'cancellation_rate', 'no_show_rate',
            'last_interaction_date', 'interaction_count_30d',
            'needs_amenities', 'budget_range_min', 'budget_range_max',
            'churn_risk_score', 'churn_probability',
            'upsell_potential_score', 'cross_sell_potential_score',
            'behavioral_features', 'engagement_features',
            'profile_updated_at'
        ]
        read_only_fields = ['id', 'customer', 'profile_updated_at']


class ChurnPredictionSerializer(serializers.ModelSerializer):
    risk_level_display = serializers.CharField(source='get_risk_level_display', read_only=True)
    prediction_status_display = serializers.CharField(source='get_prediction_status_display', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    
    class Meta:
        model = ChurnPrediction
        fields = [
            'id', 'customer', 'customer_name', 'prediction_date',
            'churn_probability', 'risk_level', 'risk_level_display',
            'contract_end_days', 'days_since_last_booking',
            'booking_trend_30d', 'spending_trend_30d',
            'engagement_score', 'satisfaction_score',
            'top_risk_factors', 'recommended_actions',
            'model_version', 'confidence_score',
            'prediction_status', 'prediction_status_display',
            'action_taken', 'action_taken_date',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']


class CustomerInteractionSerializer(serializers.ModelSerializer):
    interaction_type_display = serializers.CharField(source='get_interaction_type_display', read_only=True)
    outcome_display = serializers.CharField(source='get_outcome_display', read_only=True)
    created_by_name = serializers.CharField(source='created_by.username', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    
    class Meta:
        model = CustomerInteraction
        fields = [
            'id', 'customer', 'customer_name', 'interaction_type', 'interaction_type_display',
            'title', 'description', 'interaction_date', 'duration_minutes',
            'outcome', 'outcome_display', 'follow_up_needed', 'follow_up_date',
            'created_by', 'created_by_name',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class CustomerSerializer(serializers.ModelSerializer):
    customer_type_display = serializers.CharField(source='get_customer_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    industry_display = serializers.CharField(source='get_industry_display', read_only=True)
    company_size_display = serializers.CharField(source='get_company_size_display', read_only=True)
    
    profile = CustomerProfileSerializer(read_only=True)
    latest_churn_prediction = serializers.SerializerMethodField()
    
    contract_days_remaining = serializers.SerializerMethodField()
    contract_months_remaining = serializers.SerializerMethodField()
    customer_lifetime_months = serializers.SerializerMethodField()
    avg_spent_per_booking = serializers.SerializerMethodField()
    
    class Meta:
        model = Customer
        fields = [
            'id', 'tenant', 'name', 'code', 'customer_type', 'customer_type_display',
            'status', 'status_display', 'industry', 'industry_display',
            'company_size', 'company_size_display', 'founded_year', 'annual_revenue',
            'contact_name', 'contact_position', 'contact_phone', 'contact_email', 'contact_wechat',
            'registered_address', 'business_license', 'tax_id',
            'first_contact_date', 'first_booking_date', 'latest_booking_date',
            'total_bookings', 'total_spent', 'avg_monthly_spent',
            'contract_start_date', 'contract_end_date', 'auto_renewal',
            'tags', 'notes', 'rating',
            'created_by', 'assigned_to',
            'profile', 'latest_churn_prediction',
            'contract_days_remaining', 'contract_months_remaining',
            'customer_lifetime_months', 'avg_spent_per_booking',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def get_latest_churn_prediction(self, obj):
        latest = obj.churn_predictions.order_by('-prediction_date').first()
        if latest:
            return ChurnPredictionSerializer(latest).data
        return None
    
    def get_contract_days_remaining(self, obj):
        return obj.get_contract_days_remaining()
    
    def get_contract_months_remaining(self, obj):
        return obj.get_contract_months_remaining()
    
    def get_customer_lifetime_months(self, obj):
        return obj.get_customer_lifetime_months()
    
    def get_avg_spent_per_booking(self, obj):
        return obj.get_avg_spent_per_booking()
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        customer = super().create(validated_data)
        CustomerProfile.objects.create(customer=customer)
        return customer


class CustomerCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = [
            'name', 'code', 'customer_type', 'status', 'industry', 'company_size',
            'founded_year', 'annual_revenue',
            'contact_name', 'contact_position', 'contact_phone', 'contact_email', 'contact_wechat',
            'registered_address', 'business_license', 'tax_id',
            'first_contact_date', 'contract_start_date', 'contract_end_date', 'auto_renewal',
            'tags', 'notes', 'rating', 'assigned_to'
        ]
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        if self.context['request'].user.tenant:
            validated_data['tenant'] = self.context['request'].user.tenant
        customer = super().create(validated_data)
        CustomerProfile.objects.create(customer=customer)
        return customer


class ChurnPredictionActionSerializer(serializers.Serializer):
    action_taken = serializers.CharField(required=True)
    prediction_status = serializers.ChoiceField(choices=ChurnPrediction.PREDICTION_STATUS_CHOICES, required=False)
