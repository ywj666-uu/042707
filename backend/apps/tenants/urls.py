from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TenantViewSet, SiteViewSet

router = DefaultRouter()
router.register(r'tenants', TenantViewSet, basename='tenant')
router.register(r'sites', SiteViewSet, basename='site')

urlpatterns = [
    path('', include(router.urls)),
]
