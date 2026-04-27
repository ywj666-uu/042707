from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.db.models import Q
from datetime import datetime, timedelta
from .models import Space, SpaceType, Amenity, SpaceMaintenance
from .serializers import (
    SpaceSerializer, SpaceTypeSerializer, AmenitySerializer,
    SpaceMaintenanceSerializer, SpaceAvailabilitySerializer
)


class IsTenantMemberOrSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'get_tenant'):
            return obj.get_tenant() == request.user.tenant
        if hasattr(obj, 'site'):
            return obj.site.tenant == request.user.tenant
        return False


class SpaceTypeViewSet(viewsets.ModelViewSet):
    queryset = SpaceType.objects.all()
    serializer_class = SpaceTypeSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['is_active']


class AmenityViewSet(viewsets.ModelViewSet):
    queryset = Amenity.objects.all()
    serializer_class = AmenitySerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['is_active']


class SpaceViewSet(viewsets.ModelViewSet):
    queryset = Space.objects.all()
    serializer_class = SpaceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['site', 'space_type', 'status', 'is_active', 'booking_type']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(site__tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=True, methods=['post'])
    def check_availability(self, request, pk=None):
        space = self.get_object()
        serializer = SpaceAvailabilitySerializer(data=request.data)
        if serializer.is_valid():
            start_time = serializer.validated_data['start_time']
            end_time = serializer.validated_data['end_time']
            
            is_available = space.is_available_at(start_time, end_time)
            
            from apps.bookings.models import Booking
            conflicting_bookings = Booking.objects.filter(
                space=space,
                status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
                start_time__lt=end_time,
                end_time__gt=start_time
            )
            
            from apps.bookings.serializers import BookingSerializer
            return Response({
                'space_id': space.id,
                'space_name': space.name,
                'is_available': is_available,
                'start_time': start_time,
                'end_time': end_time,
                'conflicting_bookings': BookingSerializer(conflicting_bookings, many=True).data
            })
        return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def availability_by_date(self, request, pk=None):
        space = self.get_object()
        date_str = request.query_params.get('date', datetime.now().strftime('%Y-%m-%d'))
        
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response({'error': '无效的日期格式'}, status=status.HTTP_400_BAD_REQUEST)
        
        availability = space.get_availability_for_date(target_date)
        return Response(availability)
    
    @action(detail=False, methods=['get'])
    def available_spaces(self, request):
        date_str = request.query_params.get('date', datetime.now().strftime('%Y-%m-%d'))
        start_time_str = request.query_params.get('start_time')
        end_time_str = request.query_params.get('end_time')
        space_type = request.query_params.get('space_type')
        min_capacity = request.query_params.get('min_capacity')
        
        queryset = self.get_queryset().filter(
            is_active=True,
            status=Space.STATUS_AVAILABLE
        )
        
        if space_type:
            queryset = queryset.filter(space_type=space_type)
        
        if min_capacity:
            queryset = queryset.filter(capacity__gte=int(min_capacity))
        
        available_spaces = []
        
        if start_time_str and end_time_str:
            try:
                start_time = datetime.fromisoformat(start_time_str.replace('Z', '+00:00'))
                end_time = datetime.fromisoformat(end_time_str.replace('Z', '+00:00'))
            except ValueError:
                return Response({'error': '无效的时间格式'}, status=status.HTTP_400_BAD_REQUEST)
            
            for space in queryset:
                if space.is_available_at(start_time, end_time):
                    available_spaces.append(space)
        else:
            try:
                target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            except ValueError:
                return Response({'error': '无效的日期格式'}, status=status.HTTP_400_BAD_REQUEST)
            
            from apps.bookings.models import Booking
            for space in queryset:
                bookings = Booking.objects.filter(
                    space=space,
                    status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
                    start_time__date=target_date
                )
                if not bookings.exists():
                    available_spaces.append(space)
        
        serializer = SpaceSerializer(available_spaces, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def upcoming_bookings(self, request, pk=None):
        space = self.get_object()
        from apps.bookings.models import Booking
        from apps.bookings.serializers import BookingSerializer
        
        now = datetime.now()
        bookings = Booking.objects.filter(
            space=space,
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
            end_time__gte=now
        ).order_by('start_time')
        
        serializer = BookingSerializer(bookings, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def maintenance_history(self, request, pk=None):
        space = self.get_object()
        maintenances = space.maintenances.all().order_by('-scheduled_start')
        serializer = SpaceMaintenanceSerializer(maintenances, many=True)
        return Response(serializer.data)


class SpaceMaintenanceViewSet(viewsets.ModelViewSet):
    queryset = SpaceMaintenance.objects.all()
    serializer_class = SpaceMaintenanceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['space', 'maintenance_type', 'status']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(space__site__tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=True, methods=['post'])
    def start(self, request, pk=None):
        maintenance = self.get_object()
        if maintenance.status != SpaceMaintenance.STATUS_SCHEDULED:
            return Response({'error': '只能开始已计划的维护'}, status=status.HTTP_400_BAD_REQUEST)
        
        maintenance.status = SpaceMaintenance.STATUS_IN_PROGRESS
        maintenance.actual_start = datetime.now()
        maintenance.save()
        
        serializer = self.get_serializer(maintenance)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def complete(self, request, pk=None):
        maintenance = self.get_object()
        if maintenance.status != SpaceMaintenance.STATUS_IN_PROGRESS:
            return Response({'error': '只能完成进行中的维护'}, status=status.HTTP_400_BAD_REQUEST)
        
        maintenance.status = SpaceMaintenance.STATUS_COMPLETED
        maintenance.actual_end = datetime.now()
        maintenance.save()
        
        serializer = self.get_serializer(maintenance)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        maintenance = self.get_object()
        if maintenance.status not in [SpaceMaintenance.STATUS_SCHEDULED, SpaceMaintenance.STATUS_IN_PROGRESS]:
            return Response({'error': '无法取消此维护'}, status=status.HTTP_400_BAD_REQUEST)
        
        maintenance.status = SpaceMaintenance.STATUS_CANCELLED
        maintenance.save()
        
        serializer = self.get_serializer(maintenance)
        return Response(serializer.data)
