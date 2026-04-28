from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    InvoiceViewSet, InvoiceItemViewSet, RecurringBillingViewSet,
    UtilityUsageViewSet, UtilityAllocationViewSet, PaymentViewSet
)

router = DefaultRouter()
router.register(r'invoices', InvoiceViewSet, basename='invoice')
router.register(r'invoice-items', InvoiceItemViewSet, basename='invoiceitem')
router.register(r'recurring-billings', RecurringBillingViewSet, basename='recurringbilling')
router.register(r'utility-usages', UtilityUsageViewSet, basename='utilityusage')
router.register(r'utility-allocations', UtilityAllocationViewSet, basename='utilityallocation')
router.register(r'payments', PaymentViewSet, basename='payment')

urlpatterns = [
    path('', include(router.urls)),
]
