from django.contrib import admin
from .models import Customer, CustomerProfile, ChurnPrediction, CustomerInteraction


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('id', 'name', 'code', 'customer_type', 'status', 'industry', 'total_bookings', 'total_spent', 'created_at')
    list_filter = ('customer_type', 'status', 'industry', 'company_size', 'created_at')
    search_fields = ('name', 'code', 'contact_name', 'contact_email', 'contact_phone')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'created_at'


@admin.register(CustomerProfile)
class CustomerProfileAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'segment', 'rfm_score', 'loyalty_score', 'churn_probability', 'profile_updated_at')
    list_filter = ('segment', 'profile_updated_at')
    search_fields = ('customer__name',)
    readonly_fields = ('profile_updated_at',)


@admin.register(ChurnPrediction)
class ChurnPredictionAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'prediction_date', 'churn_probability', 'risk_level', 'prediction_status', 'created_at')
    list_filter = ('risk_level', 'prediction_status', 'prediction_date')
    search_fields = ('customer__name',)
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'prediction_date'


@admin.register(CustomerInteraction)
class CustomerInteractionAdmin(admin.ModelAdmin):
    list_display = ('id', 'customer', 'interaction_type', 'title', 'interaction_date', 'outcome', 'follow_up_needed', 'created_by')
    list_filter = ('interaction_type', 'outcome', 'follow_up_needed', 'interaction_date')
    search_fields = ('customer__name', 'title', 'description')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'interaction_date'
