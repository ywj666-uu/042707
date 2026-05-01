from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from .models import Tenant, Site, TenantConfig
from .serializers import (
    TenantSerializer, SiteSerializer, TenantConfigSerializer
)


class IsSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_superuser
    
    def has_object_permission(self, request, view, obj):
        return request.user.is_superuser


class IsTenantMember(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'tenant'):
            return obj.tenant == request.user.tenant
        return obj == request.user.tenant


class TenantViewSet(viewsets.ModelViewSet):
    queryset = Tenant.objects.all()
    serializer_class = TenantSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['status', 'plan']
    
    def get_permissions(self):
        if self.action in ['list', 'create']:
            permission_classes = [IsSuperUser]
        else:
            permission_classes = [IsSuperUser | IsTenantMember]
        return [permission() for permission in permission_classes]
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(id=self.request.user.tenant.id)
        return queryset.none()
    
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)
    
    @action(detail=True, methods=['get', 'put'])
    def config(self, request, pk=None):
        tenant = self.get_object()
        try:
            config = tenant.config
        except TenantConfig.DoesNotExist:
            config = TenantConfig.objects.create(tenant=tenant)
        
        if request.method == 'GET':
            serializer = TenantConfigSerializer(config)
            return Response(serializer.data)
        
        elif request.method == 'PUT':
            serializer = TenantConfigSerializer(config, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['get'])
    def stats(self, request, pk=None):
        tenant = self.get_object()
        from apps.spaces.models import Space
        from apps.bookings.models import Booking
        from apps.customers.models import Customer
        
        stats = {
            'users_count': tenant.get_active_users_count(),
            'spaces_count': tenant.get_active_spaces_count(),
            'sites_count': tenant.sites.count(),
            'bookings_count': Booking.objects.filter(space__site__tenant=tenant).count(),
            'customers_count': Customer.objects.filter(tenant=tenant).count(),
        }
        return Response(stats)


class SiteViewSet(viewsets.ModelViewSet):
    queryset = Site.objects.all()
    serializer_class = SiteSerializer
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['tenant', 'status', 'city']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def perform_create(self, serializer):
        if self.request.user.tenant:
            serializer.save(tenant=self.request.user.tenant)
        else:
            serializer.save()
    
    @action(detail=True, methods=['get'])
    def spaces(self, request, pk=None):
        site = self.get_object()
        from apps.spaces.serializers import SpaceSerializer
        spaces = site.spaces.filter(is_active=True)
        serializer = SpaceSerializer(spaces, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def availability(self, request, pk=None):
        site = self.get_object()
        from apps.spaces.models import Space
        from apps.bookings.models import Booking
        from datetime import datetime, timedelta
        
        date_str = request.query_params.get('date', datetime.now().strftime('%Y-%m-%d'))
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            return Response({'error': '无效的日期格式'}, status=status.HTTP_400_BAD_REQUEST)
        
        spaces = site.spaces.filter(is_active=True)
        availability = []
        
        for space in spaces:
            bookings = Booking.objects.filter(
                space=space,
                status__in=['confirmed', 'checked_in'],
                start_time__date=target_date
            )
            
            booked_slots = []
            for booking in bookings:
                booked_slots.append({
                    'start': booking.start_time.time().strftime('%H:%M'),
                    'end': booking.end_time.time().strftime('%H:%M'),
                    'booking_id': booking.id
                })
            
            availability.append({
                'space_id': space.id,
                'space_name': space.name,
                'space_type': space.space_type,
                'capacity': space.capacity,
                'booked_slots': booked_slots,
                'is_available': len(booked_slots) == 0
            })
        
        return Response({
            'site_id': site.id,
            'site_name': site.name,
            'date': target_date.isoformat(),
            'availability': availability
        })
