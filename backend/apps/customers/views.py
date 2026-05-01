from rest_framework import viewsets, permissions, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from datetime import date, timedelta
from .models import Customer, CustomerProfile, ChurnPrediction, CustomerInteraction
from .serializers import (
    CustomerSerializer, CustomerCreateSerializer, CustomerProfileSerializer,
    ChurnPredictionSerializer, CustomerInteractionSerializer,
    ChurnPredictionActionSerializer
)


class IsTenantMemberOrSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'get_tenant'):
            return obj.get_tenant() == request.user.tenant
        if hasattr(obj, 'customer'):
            return obj.customer.tenant == request.user.tenant
        return False


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['customer_type', 'status', 'industry', 'company_size', 'auto_renewal', 'rating']
    search_fields = ['name', 'code', 'contact_name', 'contact_email', 'contact_phone', 'notes']
    ordering_fields = ['name', 'total_bookings', 'total_spent', 'avg_monthly_spent', 'created_at', 'contract_end_date']
    ordering = ['-created_at']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def get_serializer_class(self):
        if self.action == 'create':
            return CustomerCreateSerializer
        return CustomerSerializer
    
    @action(detail=True, methods=['get', 'put'])
    def profile(self, request, pk=None):
        customer = self.get_object()
        try:
            profile = customer.profile
        except CustomerProfile.DoesNotExist:
            profile = CustomerProfile.objects.create(customer=customer)
        
        if request.method == 'GET':
            serializer = CustomerProfileSerializer(profile)
            return Response(serializer.data)
        
        elif request.method == 'PUT':
            serializer = CustomerProfileSerializer(profile, data=request.data, partial=True)
            if serializer.is_valid():
                serializer.save()
                return Response(serializer.data)
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
    
    @action(detail=True, methods=['post'])
    def calculate_rfm(self, request, pk=None):
        customer = self.get_object()
        try:
            profile = customer.profile
        except CustomerProfile.DoesNotExist:
            profile = CustomerProfile.objects.create(customer=customer)
        
        rfm_score = profile.calculate_rfm_score()
        profile.save()
        
        return Response({
            'customer_id': customer.id,
            'customer_name': customer.name,
            'rfm_score': rfm_score,
            'segment': profile.segment,
            'segment_display': profile.get_segment_display()
        })
    
    @action(detail=True, methods=['get'])
    def churn_predictions(self, request, pk=None):
        customer = self.get_object()
        predictions = customer.churn_predictions.order_by('-prediction_date')
        serializer = ChurnPredictionSerializer(predictions, many=True)
        return Response(serializer.data)
    
    @action(detail=True, methods=['get'])
    def interactions(self, request, pk=None):
        customer = self.get_object()
        interactions = customer.interactions.order_by('-interaction_date')
        serializer = CustomerInteractionSerializer(interactions, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def at_risk(self, request):
        today = date.today()
        thirty_days_later = today + timedelta(days=30)
        
        queryset = self.get_queryset().filter(
            status=Customer.STATUS_ACTIVE,
            contract_end_date__lte=thirty_days_later,
            contract_end_date__gte=today
        ).order_by('contract_end_date')
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        queryset = self.get_queryset()
        
        total = queryset.count()
        active = queryset.filter(status=Customer.STATUS_ACTIVE).count()
        inactive = queryset.filter(status=Customer.STATUS_INACTIVE).count()
        churned = queryset.filter(status=Customer.STATUS_CHURNED).count()
        prospect = queryset.filter(status=Customer.STATUS_PROSPECT).count()
        
        total_spent = sum(c.total_spent for c in queryset) if queryset.exists() else 0
        total_bookings = sum(c.total_bookings for c in queryset) if queryset.exists() else 0
        
        today = date.today()
        upcoming_renewals = queryset.filter(
            status=Customer.STATUS_ACTIVE,
            contract_end_date__gte=today,
            contract_end_date__lte=today + timedelta(days=30)
        ).count()
        
        return Response({
            'total': total,
            'by_status': {
                'active': active,
                'inactive': inactive,
                'churned': churned,
                'prospect': prospect
            },
            'total_spent': total_spent,
            'total_bookings': total_bookings,
            'upcoming_renewals_30d': upcoming_renewals
        })


class ChurnPredictionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ChurnPrediction.objects.all()
    serializer_class = ChurnPredictionSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['risk_level', 'prediction_status', 'prediction_date']
    ordering_fields = ['prediction_date', 'churn_probability', 'risk_level']
    ordering = ['-prediction_date', '-churn_probability']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(customer__tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=True, methods=['post'])
    def take_action(self, request, pk=None):
        prediction = self.get_object()
        serializer = ChurnPredictionActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        prediction.action_taken = serializer.validated_data['action_taken']
        prediction.action_taken_date = date.today()
        
        if 'prediction_status' in serializer.validated_data:
            prediction.prediction_status = serializer.validated_data['prediction_status']
        
        prediction.save()
        
        return Response(ChurnPredictionSerializer(prediction).data)
    
    @action(detail=False, methods=['get'])
    def high_risk(self, request):
        queryset = self.get_queryset().filter(
            risk_level__in=[ChurnPrediction.RISK_LEVEL_HIGH, ChurnPrediction.RISK_LEVEL_CRITICAL],
            prediction_status=ChurnPrediction.PREDICTION_STATUS_PENDING
        ).order_by('-churn_probability')
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        queryset = self.get_queryset().filter(prediction_date=date.today())
        
        if not queryset.exists():
            latest_prediction = self.get_queryset().order_by('-prediction_date').first()
            if latest_prediction:
                queryset = self.get_queryset().filter(prediction_date=latest_prediction.prediction_date)
        
        total = queryset.count()
        if total == 0:
            return Response({
                'total': 0,
                'by_risk_level': {},
                'avg_churn_probability': 0
            })
        
        critical = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_CRITICAL).count()
        high = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_HIGH).count()
        medium = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_MEDIUM).count()
        low = queryset.filter(risk_level=ChurnPrediction.RISK_LEVEL_LOW).count()
        
        avg_probability = sum(p.churn_probability for p in queryset) / total
        
        return Response({
            'total': total,
            'by_risk_level': {
                'critical': critical,
                'high': high,
                'medium': medium,
                'low': low
            },
            'avg_churn_probability': round(avg_probability, 2)
        })


class CustomerInteractionViewSet(viewsets.ModelViewSet):
    queryset = CustomerInteraction.objects.all()
    serializer_class = CustomerInteractionSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['customer', 'interaction_type', 'outcome', 'follow_up_needed']
    ordering_fields = ['interaction_date', 'created_at']
    ordering = ['-interaction_date']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(customer__tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=False, methods=['get'])
    def follow_ups(self, request):
        today = date.today()
        queryset = self.get_queryset().filter(
            follow_up_needed=True,
            follow_up_date__lte=today
        ).order_by('follow_up_date')
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
