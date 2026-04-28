from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    CustomerViewSet, ChurnPredictionViewSet, CustomerInteractionViewSet
)

router = DefaultRouter()
router.register(r'customers', CustomerViewSet, basename='customer')
router.register(r'churn-predictions', ChurnPredictionViewSet, basename='churnprediction')
router.register(r'interactions', CustomerInteractionViewSet, basename='customerinteraction')

urlpatterns = [
    path('', include(router.urls)),
]
