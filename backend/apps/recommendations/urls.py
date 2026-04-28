from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    UserPreferenceViewSet, SpaceRatingViewSet, RecommendationViewSet,
    UserSimilarityViewSet, SpaceSimilarityViewSet, RecommendationFeedbackViewSet
)

router = DefaultRouter()
router.register(r'preferences', UserPreferenceViewSet, basename='userpreference')
router.register(r'ratings', SpaceRatingViewSet, basename='spacerating')
router.register(r'recommendations', RecommendationViewSet, basename='recommendation')
router.register(r'user-similarities', UserSimilarityViewSet, basename='usersimilarity')
router.register(r'space-similarities', SpaceSimilarityViewSet, basename='spacesimilarity')
router.register(r'feedbacks', RecommendationFeedbackViewSet, basename='recommendationfeedback')

urlpatterns = [
    path('', include(router.urls)),
]
