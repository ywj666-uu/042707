from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework import permissions
from drf_yasg.views import get_schema_view
from drf_yasg import openapi

schema_view = get_schema_view(
    openapi.Info(
        title="联合办公空间智慧运营平台 API",
        default_version='v1',
        description="面向联合办公空间的多站点智慧运营与深度决策分析平台 API 文档",
        terms_of_service="https://www.example.com/terms/",
        contact=openapi.Contact(email="contact@example.com"),
        license=openapi.License(name="BSD License"),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('apps.accounts.urls')),
    path('api/tenants/', include('apps.tenants.urls')),
    path('api/spaces/', include('apps.spaces.urls')),
    path('api/bookings/', include('apps.bookings.urls')),
    path('api/customers/', include('apps.customers.urls')),
    path('api/billing/', include('apps.billing.urls')),
    path('api/recommendations/', include('apps.recommendations.urls')),
    path('api/ai/', include('apps.ai_engine.urls')),
    path('swagger/', schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
    path('redoc/', schema_view.with_ui('redoc', cache_timeout=0), name='schema-redoc'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
