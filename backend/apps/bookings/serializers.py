from rest_framework import serializers
from django.utils import timezone
from .models import Booking, BookingConflict, BookingHistory
from apps.spaces.serializers import SpaceSerializer
from apps.customers.serializers import CustomerSerializer
from apps.accounts.serializers import UserSerializer


class BookingHistorySerializer(serializers.ModelSerializer):
    performed_by = UserSerializer(read_only=True)
    action_display = serializers.CharField(source='get_action_display', read_only=True)
    
    class Meta:
        model = BookingHistory
        fields = [
            'id', 'booking', 'action', 'action_display', 'description',
            'old_status', 'new_status', 'old_payment_status', 'new_payment_status',
            'amount_changed', 'performed_by', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class BookingConflictSerializer(serializers.ModelSerializer):
    conflict_type_display = serializers.CharField(source='get_conflict_type_display', read_only=True)
    resolved_by = UserSerializer(read_only=True)
    
    class Meta:
        model = BookingConflict
        fields = [
            'id', 'booking', 'conflicting_booking', 'conflict_type',
            'conflict_type_display', 'description', 'start_time', 'end_time',
            'resolved', 'resolved_at', 'resolved_by', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class BookingSerializer(serializers.ModelSerializer):
    space_detail = SpaceSerializer(source='space', read_only=True)
    customer_detail = CustomerSerializer(source='customer', read_only=True)
    created_by = UserSerializer(read_only=True)
    assigned_to = UserSerializer(read_only=True)
    
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    booking_type_display = serializers.CharField(source='get_booking_type_display', read_only=True)
    payment_status_display = serializers.CharField(source='get_payment_status_display', read_only=True)
    
    duration_hours = serializers.SerializerMethodField()
    can_cancel = serializers.SerializerMethodField()
    refund_percentage = serializers.SerializerMethodField()
    has_conflict = serializers.SerializerMethodField()
    
    class Meta:
        model = Booking
        fields = [
            'id', 'booking_number', 'space', 'space_detail', 'customer', 'customer_detail',
            'booking_type', 'booking_type_display', 'status', 'status_display',
            'payment_status', 'payment_status_display',
            'start_time', 'end_time', 'actual_checkin_time', 'actual_checkout_time',
            'guests_count', 'purpose', 'notes',
            'hourly_rate', 'daily_rate', 'monthly_rate',
            'base_amount', 'discount_amount', 'tax_amount', 'extra_charges',
            'total_amount', 'paid_amount',
            'discount_code', 'invoice_needed', 'invoice_info',
            'is_recurring', 'recurring_rule', 'parent_booking',
            'cancellation_reason', 'cancellation_time', 'refund_amount',
            'created_by', 'assigned_to',
            'duration_hours', 'can_cancel', 'refund_percentage', 'has_conflict',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'booking_number', 'created_by', 'created_at', 'updated_at',
            'duration_hours', 'can_cancel', 'refund_percentage', 'has_conflict'
        ]
    
    def get_duration_hours(self, obj):
        return obj.get_duration_hours()
    
    def get_can_cancel(self, obj):
        return obj.can_cancel()
    
    def get_refund_percentage(self, obj):
        return obj.get_cancellation_refund_percentage()
    
    def get_has_conflict(self, obj):
        return obj.has_conflict()
    
    def validate(self, attrs):
        start_time = attrs.get('start_time')
        end_time = attrs.get('end_time')
        
        if start_time and end_time:
            if start_time >= end_time:
                raise serializers.ValidationError('开始时间必须早于结束时间')
            
            if start_time < timezone.now():
                raise serializers.ValidationError('开始时间不能早于当前时间')
        
        space = attrs.get('space')
        if space:
            guests_count = attrs.get('guests_count', 1)
            if guests_count > space.capacity:
                raise serializers.ValidationError(f'客人数量超过空间容量，最大容量为 {space.capacity} 人')
        
        return attrs
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        booking = Booking(**validated_data)
        
        if booking.has_conflict(exclude_self=False):
            conflicting_bookings = booking.get_conflicting_bookings()
            conflict_info = []
            for conf in conflicting_bookings:
                conflict_info.append({
                    'booking_id': conf.id,
                    'booking_number': conf.booking_number,
                    'start_time': conf.start_time,
                    'end_time': conf.end_time
                })
            raise serializers.ValidationError({
                'error': '该时间段已有预订',
                'conflicting_bookings': conflict_info
            })
        
        booking.save()
        return booking


class BookingCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Booking
        fields = [
            'space', 'customer', 'booking_type', 'start_time', 'end_time',
            'guests_count', 'purpose', 'notes', 'discount_code',
            'invoice_needed', 'invoice_info', 'is_recurring', 'recurring_rule'
        ]
    
    def validate(self, attrs):
        start_time = attrs.get('start_time')
        end_time = attrs.get('end_time')
        space = attrs.get('space')
        
        if start_time and end_time:
            if start_time >= end_time:
                raise serializers.ValidationError('开始时间必须早于结束时间')
            
            if start_time < timezone.now():
                raise serializers.ValidationError('开始时间不能早于当前时间')
        
        if space:
            guests_count = attrs.get('guests_count', 1)
            if guests_count > space.capacity:
                raise serializers.ValidationError(f'客人数量超过空间容量，最大容量为 {space.capacity} 人')
        
        return attrs


class BookingUpdateStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=Booking.STATUS_CHOICES)
    notes = serializers.CharField(required=False, allow_blank=True)


class BookingPaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    payment_method = serializers.CharField(max_length=50, required=False)
    notes = serializers.CharField(required=False, allow_blank=True)


class BookingCancelSerializer(serializers.Serializer):
    reason = serializers.CharField(required=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class BookingCheckinSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)


class BookingCheckoutSerializer(serializers.Serializer):
    notes = serializers.CharField(required=False, allow_blank=True)
    extra_charges = serializers.DecimalField(max_digits=12, decimal_places=2, required=False, default=0)
