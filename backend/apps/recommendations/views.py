from rest_framework import viewsets, permissions, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from datetime import date, timedelta
from django.db.models import Count, Sum, Avg
from .models import UserPreference, SpaceRating, Recommendation, UserSimilarity, SpaceSimilarity, RecommendationFeedback
from .serializers import (
    UserPreferenceSerializer, SpaceRatingSerializer, RecommendationSerializer,
    UserSimilaritySerializer, SpaceSimilaritySerializer, RecommendationFeedbackSerializer,
    RecommendationRequestSerializer, SimilarSpaceRequestSerializer
)
from .services.collaborative_filtering import collaborative_service
from apps.customers.models import Customer
from apps.spaces.models import Space


class IsTenantMemberOrSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'get_tenant'):
            return obj.get_tenant() == request.user.tenant
        return False


class UserPreferenceViewSet(viewsets.ModelViewSet):
    queryset = UserPreference.objects.all()
    serializer_class = UserPreferenceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['customer', 'explicit_preferences']
    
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
    
    @action(detail=False, methods=['get'])
    def my_preferences(self, request):
        if not request.user.tenant:
            return Response({'error': '用户未关联租户'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            customer = Customer.objects.get(
                tenant=request.user.tenant,
                contact_email=request.user.email
            )
        except Customer.DoesNotExist:
            return Response({'error': '未找到对应的客户记录'}, status=status.HTTP_404_NOT_FOUND)
        
        try:
            preference = UserPreference.objects.get(customer=customer, tenant=request.user.tenant)
        except UserPreference.DoesNotExist:
            preference = UserPreference.objects.create(
                customer=customer,
                tenant=request.user.tenant
            )
        
        serializer = self.get_serializer(preference)
        return Response(serializer.data)


class SpaceRatingViewSet(viewsets.ModelViewSet):
    queryset = SpaceRating.objects.all()
    serializer_class = SpaceRatingSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['customer', 'space', 'rating', 'is_verified']
    ordering_fields = ['rating', 'rated_at', 'helpful_count']
    ordering = ['-rated_at']
    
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
    
    @action(detail=True, methods=['post'])
    def mark_helpful(self, request, pk=None):
        rating = self.get_object()
        rating.helpful_count += 1
        rating.is_helpful = True
        rating.save()
        return Response({'helpful_count': rating.helpful_count})
    
    @action(detail=False, methods=['get'])
    def space_ratings(self, request):
        space_id = request.query_params.get('space_id')
        if not space_id:
            return Response({'error': '请提供space_id参数'}, status=status.HTTP_400_BAD_REQUEST)
        
        ratings = self.get_queryset().filter(space_id=space_id, is_verified=True)
        
        avg_rating = ratings.aggregate(avg=Avg('rating'))['avg'] or 0
        
        page = self.paginate_queryset(ratings)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response({
                'average_rating': round(avg_rating, 2),
                'total_count': ratings.count(),
                'ratings': serializer.data
            })
        
        serializer = self.get_serializer(ratings, many=True)
        return Response({
            'average_rating': round(avg_rating, 2),
            'total_count': ratings.count(),
            'ratings': serializer.data
        })


class RecommendationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Recommendation.objects.all()
    serializer_class = RecommendationSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['customer', 'recommendation_type', 'scenario', 'was_clicked', 'was_booked', 'recommendation_date']
    ordering_fields = ['score', 'rank', 'recommendation_date']
    ordering = ['-recommendation_date', '-score']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    @action(detail=False, methods=['post'])
    def get_recommendations(self, request):
        serializer = RecommendationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        tenant = request.user.tenant
        
        customer_id = serializer.validated_data.get('customer_id')
        count = serializer.validated_data.get('count', 10)
        scenario = serializer.validated_data.get('scenario')
        space_type = serializer.validated_data.get('space_type')
        site_id = serializer.validated_data.get('site_id')
        start_time = serializer.validated_data.get('start_time')
        end_time = serializer.validated_data.get('end_time')
        
        recommendations = []
        
        if customer_id:
            recommendations = collaborative_service.get_personalized_recommendations(
                customer_id=customer_id,
                top_n=count,
                tenant=tenant,
                scenario=scenario,
                space_type=space_type,
                site_id=site_id,
                start_time=start_time,
                end_time=end_time
            )
        
        if not recommendations:
            recommendations = collaborative_service.popularity_recommendation(
                top_n=count,
                tenant=tenant,
                space_type=space_type
            )
        
        result = []
        for rank, rec in enumerate(recommendations, 1):
            result.append({
                'space': {
                    'id': rec['space'].id,
                    'name': rec['space'].name,
                    'code': rec['space'].code,
                    'space_type': rec['space'].space_type,
                    'space_type_display': rec['space'].get_space_type_display(),
                    'capacity': rec['space'].capacity,
                    'floor': rec['space'].floor,
                    'hourly_rate': float(rec['space'].hourly_rate) if rec['space'].hourly_rate else None,
                    'daily_rate': float(rec['space'].daily_rate) if rec['space'].daily_rate else None,
                    'monthly_rate': float(rec['space'].monthly_rate) if rec['space'].monthly_rate else None,
                    'amenities': rec['space'].amenities,
                    'images': rec['space'].images,
                    'site': {
                        'id': rec['space'].site.id,
                        'name': rec['space'].site.name
                    }
                },
                'score': float(rec['score']),
                'rank': rank,
                'recommendation_type': rec['recommendation_type'],
                'reason': rec.get('reason', '')
            })
        
        return Response({
            'count': len(result),
            'scenario': scenario,
            'recommendations': result
        })
    
    @action(detail=False, methods=['post'])
    def similar_spaces(self, request):
        serializer = SimilarSpaceRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        space_id = serializer.validated_data['space_id']
        count = serializer.validated_data['count']
        include_content = serializer.validated_data['include_content_similarity']
        include_collaborative = serializer.validated_data['include_collaborative_similarity']
        
        tenant = request.user.tenant
        
        similar_spaces = collaborative_service.get_similar_spaces(
            space_id=space_id,
            top_n=count,
            tenant=tenant,
            include_content=include_content,
            include_collaborative=include_collaborative
        )
        
        result = []
        for rank, rec in enumerate(similar_spaces, 1):
            result.append({
                'space': {
                    'id': rec['space'].id,
                    'name': rec['space'].name,
                    'code': rec['space'].code,
                    'space_type': rec['space'].space_type,
                    'space_type_display': rec['space'].get_space_type_display(),
                    'capacity': rec['space'].capacity,
                    'floor': rec['space'].floor,
                    'hourly_rate': float(rec['space'].hourly_rate) if rec['space'].hourly_rate else None,
                    'daily_rate': float(rec['space'].daily_rate) if rec['space'].daily_rate else None,
                    'monthly_rate': float(rec['space'].monthly_rate) if rec['space'].monthly_rate else None,
                    'amenities': rec['space'].amenities,
                    'site': {
                        'id': rec['space'].site.id,
                        'name': rec['space'].site.name
                    }
                },
                'similarity_score': float(rec['score']),
                'similarity_type': rec['similarity_type'],
                'rank': rank,
                'reason': rec.get('reason', '')
            })
        
        return Response({
            'target_space_id': space_id,
            'count': len(result),
            'similar_spaces': result
        })
    
    @action(detail=True, methods=['post'])
    def record_click(self, request, pk=None):
        recommendation = self.get_object()
        recommendation.was_clicked = True
        recommendation.click_count += 1
        recommendation.save()
        
        return Response({
            'was_clicked': recommendation.was_clicked,
            'click_count': recommendation.click_count
        })
    
    @action(detail=False, methods=['get'])
    def my_recommendations(self, request):
        if not request.user.tenant:
            return Response({'error': '用户未关联租户'}, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            customer = Customer.objects.get(
                tenant=request.user.tenant,
                contact_email=request.user.email
            )
        except Customer.DoesNotExist:
            recommendations = collaborative_service.popularity_recommendation(
                top_n=10,
                tenant=request.user.tenant
            )
            result = []
            for rank, rec in enumerate(recommendations, 1):
                result.append({
                    'space_id': rec['space'].id,
                    'space_name': rec['space'].name,
                    'score': float(rec['score']),
                    'rank': rank,
                    'recommendation_type': rec['recommendation_type'],
                    'reason': rec.get('reason', '')
                })
            return Response({
                'customer_id': None,
                'recommendations': result
            })
        
        today = date.today()
        recommendations = Recommendation.objects.filter(
            customer=customer,
            tenant=request.user.tenant,
            recommendation_date=today
        ).order_by('rank')
        
        if not recommendations:
            personalized = collaborative_service.get_personalized_recommendations(
                customer_id=customer.id,
                top_n=10,
                tenant=request.user.tenant
            )
            
            collaborative_service.save_recommendations(
                customer=customer,
                recommendations=personalized,
                scenario=Recommendation.RECOMMENDATION_SCENARIO_PERSONAL,
                tenant=request.user.tenant
            )
            
            result = []
            for rank, rec in enumerate(personalized, 1):
                result.append({
                    'space_id': rec['space'].id,
                    'space_name': rec['space'].name,
                    'score': float(rec['score']),
                    'rank': rank,
                    'recommendation_type': rec['recommendation_type'],
                    'reason': rec.get('reason', '')
                })
        else:
            result = []
            for rec in recommendations:
                result.append({
                    'space_id': rec.space.id,
                    'space_name': rec.space.name,
                    'score': float(rec.score),
                    'rank': rec.rank,
                    'recommendation_type': rec.recommendation_type,
                    'reason': rec.reason,
                    'was_clicked': rec.was_clicked,
                    'was_booked': rec.was_booked
                })
        
        return Response({
            'customer_id': customer.id,
            'customer_name': customer.name,
            'recommendations': result
        })


class UserSimilarityViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = UserSimilarity.objects.all()
    serializer_class = UserSimilaritySerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['customer1', 'customer2']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()


class SpaceSimilarityViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = SpaceSimilarity.objects.all()
    serializer_class = SpaceSimilaritySerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['space1', 'space2', 'space_type_match', 'site_match']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()


class RecommendationFeedbackViewSet(viewsets.ModelViewSet):
    queryset = RecommendationFeedback.objects.all()
    serializer_class = RecommendationFeedbackSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['customer', 'space', 'feedback_type', 'recommendation']
    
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
