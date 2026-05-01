from django.utils.deprecation import MiddlewareMixin
from django.http import JsonResponse
from .models import Tenant


class TenantMiddleware(MiddlewareMixin):
    def process_request(self, request):
        tenant = None
        
        tenant_id = request.META.get('HTTP_X_TENANT_ID')
        if tenant_id:
            try:
                tenant = Tenant.objects.get(id=tenant_id)
            except Tenant.DoesNotExist:
                pass
        
        if not tenant and request.user.is_authenticated:
            tenant = request.user.tenant
        
        request.tenant = tenant
        
        return None
    
    def process_view(self, request, view_func, view_args, view_kwargs):
        from rest_framework.permissions import IsAuthenticated
        from rest_framework.views import APIView
        
        if hasattr(view_func, 'cls'):
            view_class = view_func.cls
            if issubclass(view_class, APIView):
                permission_classes = getattr(view_class, 'permission_classes', [])
                for perm in permission_classes:
                    if issubclass(perm, IsAuthenticated):
                        if not request.user.is_authenticated:
                            return None
                        
                        if not request.tenant and not request.user.is_superuser:
                            return JsonResponse(
                                {'error': '用户未关联租户，请联系管理员'},
                                status=403
                            )
                        
                        if request.tenant and request.tenant.status != 'active':
                            return JsonResponse(
                                {'error': f'租户状态异常: {request.tenant.get_status_display()}'},
                                status=403
                            )
        
        return None
