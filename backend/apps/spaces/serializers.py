from rest_framework import serializers
from .models import Space, SpaceType, Amenity, SpaceMaintenance
from apps.tenants.serializers import SiteSerializer


class SpaceTypeSerializer(serializers.ModelSerializer):
    class Meta:
        model = SpaceType
        fields = '__all__'
        read_only_fields = ['id', 'created_at', 'updated_at']


class AmenitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Amenity
        fields = '__all__'
        read_only_fields = ['id', 'created_at', 'updated_at']


class SpaceSerializer(serializers.ModelSerializer):
    site_detail = SiteSerializer(source='site', read_only=True)
    space_type_display = serializers.CharField(source='get_space_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    booking_type_display = serializers.CharField(source='get_booking_type_display', read_only=True)
    
    class Meta:
        model = Space
        fields = [
            'id', 'site', 'site_detail', 'name', 'code', 'space_type', 'space_type_display',
            'description', 'status', 'status_display', 'is_active',
            'floor', 'area', 'capacity',
            'booking_type', 'booking_type_display',
            'hourly_rate', 'daily_rate', 'monthly_rate',
            'min_booking_hours', 'max_booking_hours',
            'advance_booking_days', 'cancellation_hours',
            'amenities', 'images', 'layout_image',
            'tags', 'notes',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class SpaceMaintenanceSerializer(serializers.ModelSerializer):
    space_detail = SpaceSerializer(source='space', read_only=True)
    maintenance_type_display = serializers.CharField(source='get_maintenance_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    
    class Meta:
        model = SpaceMaintenance
        fields = [
            'id', 'space', 'space_detail', 'title', 'description',
            'maintenance_type', 'maintenance_type_display',
            'status', 'status_display',
            'scheduled_start', 'scheduled_end',
            'actual_start', 'actual_end',
            'assigned_to', 'cost', 'notes',
            'created_by', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class SpaceAvailabilitySerializer(serializers.Serializer):
    start_time = serializers.DateTimeField()
    end_time = serializers.DateTimeField()
    
    def validate(self, attrs):
        if attrs['start_time'] >= attrs['end_time']:
            raise serializers.ValidationError('开始时间必须早于结束时间')
        return attrs


class SpaceAvailabilityResponseSerializer(serializers.Serializer):
    space_id = serializers.IntegerField()
    space_name = serializers.CharField()
    is_available = serializers.BooleanField()
    conflicting_bookings = serializers.ListField(child=serializers.DictField(), required=False)
