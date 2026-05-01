from django.contrib import admin
from .models import Tenant, Site, TenantConfig


@admin.register(Tenant)
class TenantAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'status', 'plan', 'max_users', 'created_at')
    list_filter = ('status', 'plan', 'created_at')
    search_fields = ('name', 'code', 'contact_name', 'contact_email')
    readonly_fields = ('created_at', 'updated_at')
    filter_horizontal = ()


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'tenant', 'status', 'city', 'created_at')
    list_filter = ('status', 'tenant', 'city', 'created_at')
    search_fields = ('name', 'code', 'address', 'city')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(TenantConfig)
class TenantConfigAdmin(admin.ModelAdmin):
    list_display = ('id', 'tenant', 'default_currency', 'booking_advance_days', 'created_at')
    list_filter = ('default_currency', 'created_at')
    search_fields = ('tenant__name',)
    readonly_fields = ('created_at', 'updated_at')
