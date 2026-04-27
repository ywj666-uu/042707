from rest_framework import serializers
from .models import Tenant, Site, TenantConfig


class TenantConfigSerializer(serializers.ModelSerializer):
    class Meta:
        model = TenantConfig
        fields = '__all__'
        read_only_fields = ['id', 'tenant', 'created_at', 'updated_at']


class TenantSerializer(serializers.ModelSerializer):
    config = TenantConfigSerializer(read_only=True)
    active_users_count = serializers.SerializerMethodField()
    active_spaces_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Tenant
        fields = [
            'id', 'name', 'code', 'logo', 'description', 'status', 'plan',
            'max_users', 'max_spaces', 'max_bookings_per_month',
            'contact_name', 'contact_email', 'contact_phone',
            'address', 'city', 'province', 'country', 'postal_code',
            'trial_start_date', 'trial_end_date',
            'subscription_start_date', 'subscription_end_date',
            'config', 'active_users_count', 'active_spaces_count',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def get_active_users_count(self, obj):
        return obj.get_active_users_count()
    
    def get_active_spaces_count(self, obj):
        return obj.get_active_spaces_count()
    
    def create(self, validated_data):
        tenant = Tenant.objects.create(**validated_data)
        TenantConfig.objects.create(tenant=tenant)
        return tenant


class SiteSerializer(serializers.ModelSerializer):
    active_spaces_count = serializers.SerializerMethodField()
    total_capacity = serializers.SerializerMethodField()
    
    class Meta:
        model = Site
        fields = [
            'id', 'tenant', 'name', 'code', 'description', 'status',
            'address', 'city', 'province', 'country', 'postal_code',
            'latitude', 'longitude', 'total_floors',
            'opening_time', 'closing_time',
            'contact_name', 'contact_email', 'contact_phone',
            'amenities', 'images',
            'active_spaces_count', 'total_capacity',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'tenant', 'created_at', 'updated_at']
    
    def get_active_spaces_count(self, obj):
        return obj.get_active_spaces_count()
    
    def get_total_capacity(self, obj):
        return obj.get_total_capacity()
