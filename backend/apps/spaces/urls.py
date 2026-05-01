from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    SpaceViewSet, SpaceTypeViewSet, AmenityViewSet, SpaceMaintenanceViewSet
)

router = DefaultRouter()
router.register(r'spaces', SpaceViewSet, basename='space')
router.register(r'space-types', SpaceTypeViewSet, basename='spacetype')
router.register(r'amenities', AmenityViewSet, basename='amenity')
router.register(r'maintenances', SpaceMaintenanceViewSet, basename='spacemaintenance')

urlpatterns = [
    path('', include(router.urls)),
]
