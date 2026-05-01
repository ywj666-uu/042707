from django.contrib import admin
from .models import Space, SpaceType, Amenity, SpaceMaintenance


@admin.register(Space)
class SpaceAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'space_type', 'site', 'status', 'capacity', 'is_active', 'created_at')
    list_filter = ('space_type', 'status', 'is_active', 'site', 'booking_type', 'created_at')
    search_fields = ('name', 'code', 'description')
    readonly_fields = ('created_at', 'updated_at')
    filter_horizontal = ()


@admin.register(SpaceType)
class SpaceTypeAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'icon', 'color', 'is_active', 'sort_order', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'code', 'description')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Amenity)
class AmenityAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'icon', 'is_active', 'sort_order', 'created_at')
    list_filter = ('is_active', 'created_at')
    search_fields = ('name', 'code', 'description')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(SpaceMaintenance)
class SpaceMaintenanceAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'space', 'maintenance_type', 'status', 'scheduled_start', 'scheduled_end', 'created_at')
    list_filter = ('maintenance_type', 'status', 'scheduled_start', 'created_at')
    search_fields = ('title', 'description', 'space__name')
    readonly_fields = ('created_at', 'updated_at')
