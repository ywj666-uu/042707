from rest_framework import viewsets, permissions, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from datetime import datetime, timedelta
from django.db.models import Q
from .models import Booking, BookingConflict, BookingHistory
from .serializers import (
    BookingSerializer, BookingCreateSerializer, BookingUpdateStatusSerializer,
    BookingPaymentSerializer, BookingCancelSerializer, BookingCheckinSerializer,
    BookingCheckoutSerializer, BookingConflictSerializer, BookingHistorySerializer
)


class IsTenantMemberOrSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'get_tenant'):
            return obj.get_tenant() == request.user.tenant
        return False


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['space', 'customer', 'status', 'payment_status', 'booking_type', 'is_recurring']
    search_fields = ['booking_number', 'purpose', 'notes']
    ordering_fields = ['start_time', 'end_time', 'created_at', 'total_amount']
    ordering = ['-created_at']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(space__site__tenant=self.request.user.tenant)
        return queryset.none()
    
    def get_serializer_class(self):
        if self.action == 'create':
            return BookingCreateSerializer
        return BookingSerializer
    
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        try:
            self.perform_create(serializer)
        except Exception as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)
        
        headers = self.get_success_headers(serializer.data)
        booking = Booking.objects.get(id=serializer.instance.id)
        output_serializer = BookingSerializer(booking)
        return Response(output_serializer.data, status=status.HTTP_201_CREATED, headers=headers)
    
    def perform_create(self, serializer):
        booking = serializer.save(created_by=self.request.user)
        self._create_history(booking, BookingHistory.ACTION_CREATED, '预订已创建')
    
    def _create_history(self, booking, action, description, old_status=None, new_status=None, 
                        old_payment_status=None, new_payment_status=None, amount_changed=None):
        BookingHistory.objects.create(
            booking=booking,
            action=action,
            description=description,
            old_status=old_status,
            new_status=new_status,
            old_payment_status=old_payment_status,
            new_payment_status=new_payment_status,
            amount_changed=amount_changed,
            performed_by=self.request.user
        )
    
    @action(detail=True, methods=['post'])
    def confirm(self, request, pk=None):
        booking = self.get_object()
        if booking.status != Booking.STATUS_PENDING and booking.status != Booking.STATUS_DRAFT:
            return Response({'error': '只能确认待确认或草稿状态的预订'}, status=status.HTTP_400_BAD_REQUEST)
        
        old_status = booking.status
        booking.status = Booking.STATUS_CONFIRMED
        booking.save()
        
        self._create_history(
            booking, BookingHistory.ACTION_STATUS_CHANGED,
            f'预订状态从 {booking.get_status_display()} 变更为已确认',
            old_status=old_status, new_status=Booking.STATUS_CONFIRMED
        )
        
        serializer = self.get_serializer(booking)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def checkin(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingCheckinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        if booking.status != Booking.STATUS_CONFIRMED:
            return Response({'error': '只能签到已确认的预订'}, status=status.HTTP_400_BAD_REQUEST)
        
        old_status = booking.status
        booking.status = Booking.STATUS_CHECKED_IN
        booking.actual_checkin_time = timezone.now()
        booking.save()
        
        notes = serializer.validated_data.get('notes', '')
        self._create_history(
            booking, BookingHistory.ACTION_CHECKED_IN,
            f'客人已签到{": " + notes if notes else ""}',
            old_status=old_status, new_status=Booking.STATUS_CHECKED_IN
        )
        
        serializer = self.get_serializer(booking)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def checkout(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingCheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        if booking.status != Booking.STATUS_CHECKED_IN:
            return Response({'error': '只能签退已签到的预订'}, status=status.HTTP_400_BAD_REQUEST)
        
        extra_charges = serializer.validated_data.get('extra_charges', 0)
        if extra_charges > 0:
            booking.extra_charges += extra_charges
            booking.calculate_total()
        
        old_status = booking.status
        booking.status = Booking.STATUS_COMPLETED
        booking.actual_checkout_time = timezone.now()
        booking.save()
        
        notes = serializer.validated_data.get('notes', '')
        self._create_history(
            booking, BookingHistory.ACTION_CHECKED_OUT,
            f'客人已签退{": " + notes if notes else ""}',
            old_status=old_status, new_status=Booking.STATUS_COMPLETED,
            amount_changed=extra_charges if extra_charges > 0 else None
        )
        
        serializer = self.get_serializer(booking)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        if booking.status in [Booking.STATUS_CANCELLED, Booking.STATUS_COMPLETED, Booking.STATUS_NO_SHOW]:
            return Response({'error': '无法取消此预订'}, status=status.HTTP_400_BAD_REQUEST)
        
        if not booking.can_cancel():
            return Response({'error': '已过取消期限，无法取消预订'}, status=status.HTTP_400_BAD_REQUEST)
        
        refund_percentage = booking.get_cancellation_refund_percentage()
        refund_amount = (booking.paid_amount * refund_percentage) / 100 if refund_percentage > 0 else 0
        
        old_status = booking.status
        booking.status = Booking.STATUS_CANCELLED
        booking.cancellation_reason = serializer.validated_data['reason']
        booking.cancellation_time = timezone.now()
        booking.refund_amount = refund_amount
        booking.save()
        
        notes = serializer.validated_data.get('notes', '')
        self._create_history(
            booking, BookingHistory.ACTION_CANCELLED,
            f'预订已取消，原因: {serializer.validated_data["reason"]}{"; " + notes if notes else ""}',
            old_status=old_status, new_status=Booking.STATUS_CANCELLED,
            amount_changed=-refund_amount if refund_amount > 0 else None
        )
        
        serializer = self.get_serializer(booking)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def record_payment(self, request, pk=None):
        booking = self.get_object()
        serializer = BookingPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        amount = serializer.validated_data['amount']
        old_payment_status = booking.payment_status
        booking.paid_amount += amount
        
        if booking.paid_amount >= booking.total_amount:
            booking.payment_status = Booking.PAYMENT_STATUS_PAID
        elif booking.paid_amount > 0:
            booking.payment_status = Booking.PAYMENT_STATUS_PARTIAL
        
        booking.save()
        
        payment_method = serializer.validated_data.get('payment_method', '')
        notes = serializer.validated_data.get('notes', '')
        self._create_history(
            booking, BookingHistory.ACTION_PAYMENT_RECEIVED,
            f'收到付款 {amount} 元{payment_method and "，支付方式: " + payment_method}{notes and "，备注: " + notes}',
            old_payment_status=old_payment_status,
            new_payment_status=booking.payment_status,
            amount_changed=amount
        )
        
        serializer = self.get_serializer(booking)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def conflicts(self, request, pk=None):
        booking = self.get_object()
        conflicts = booking.conflicts.all()
        serializer = BookingConflictSerializer(conflicts, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        booking = self.get_object()
        history = booking.history.all()
        serializer = BookingHistorySerializer(history, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def upcoming(self, request):
        now = timezone.now()
        end_time = now + timedelta(days=7)
        
        bookings = self.get_queryset().filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
            start_time__gte=now,
            start_time__lte=end_time
        ).order_by('start_time')
        
        serializer = self.get_serializer(bookings, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def today(self, request):
        today = timezone.now().date()
        
        bookings = self.get_queryset().filter(
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
            start_time__date=today
        ).order_by('start_time')
        
        serializer = self.get_serializer(bookings, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def by_date_range(self, request):
        start_date_str = request.query_params.get('start_date')
        end_date_str = request.query_params.get('end_date')
        
        if not start_date_str or not end_date_str:
            return Response({'error': '请提供开始日期和结束日期'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response({'error': '无效的日期格式'}, status=status.HTTP_400_BAD_REQUEST)
        
        bookings = self.get_queryset().filter(
            start_time__date__gte=start_date,
            end_time__date__lte=end_date
        ).order_by('start_time')
        
        serializer = self.get_serializer(bookings, many=True)
        return Response(serializer.data)


class BookingConflictViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BookingConflict.objects.all()
    serializer_class = BookingConflictSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['booking', 'conflict_type', 'resolved']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(booking__space__site__tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=True, methods=['post'])
    def resolve(self, request, pk=None):
        conflict = self.get_object()
        if conflict.resolved:
            return Response({'error': '此冲突已解决'}, status=status.HTTP_400_BAD_REQUEST)
        
        conflict.resolved = True
        conflict.resolved_at = timezone.now()
        conflict.resolved_by = request.user
        conflict.save()
        
        serializer = self.get_serializer(conflict)
        return Response(serializer.data)


class BookingHistoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BookingHistory.objects.all()
    serializer_class = BookingHistorySerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['booking', 'action']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(booking__space__site__tenant=self.request.user.tenant)
        return queryset.none()
