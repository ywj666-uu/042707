from django.contrib import admin
from .models import Invoice, InvoiceItem, RecurringBilling, UtilityUsage, UtilityAllocation, Payment


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    fields = ('item_type', 'description', 'quantity', 'unit', 'unit_price', 'discount_rate', 'line_total')
    readonly_fields = ('line_total',)


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('id', 'invoice_number', 'customer', 'invoice_type', 'status', 'total_amount', 'paid_amount', 'balance_amount', 'issue_date', 'due_date', 'created_at')
    list_filter = ('invoice_type', 'status', 'issue_date', 'due_date', 'created_at')
    search_fields = ('invoice_number', 'customer__name', 'invoice_to_name')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'created_at'
    inlines = [InvoiceItemInline]


@admin.register(InvoiceItem)
class InvoiceItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'invoice', 'item_type', 'description', 'quantity', 'unit_price', 'line_total', 'created_at')
    list_filter = ('item_type', 'created_at')
    search_fields = ('description', 'invoice__invoice_number')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(RecurringBilling)
class RecurringBillingAdmin(admin.ModelAdmin):
    list_display = ('id', 'reference', 'customer', 'space', 'frequency', 'status', 'amount', 'start_date', 'next_billing_date', 'created_at')
    list_filter = ('frequency', 'status', 'start_date', 'created_at')
    search_fields = ('reference', 'customer__name', 'space__name')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'created_at'


@admin.register(UtilityUsage)
class UtilityUsageAdmin(admin.ModelAdmin):
    list_display = ('id', 'utility_type', 'space', 'customer', 'previous_reading', 'current_reading', 'usage_amount', 'total_amount', 'reading_date', 'is_billed', 'created_at')
    list_filter = ('utility_type', 'is_billed', 'reading_date', 'created_at')
    search_fields = ('space__name', 'customer__name')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'reading_date'


@admin.register(UtilityAllocation)
class UtilityAllocationAdmin(admin.ModelAdmin):
    list_display = ('id', 'utility_type', 'space', 'customer', 'allocation_method', 'allocated_usage', 'allocated_amount', 'is_billed', 'created_at')
    list_filter = ('utility_type', 'allocation_method', 'is_billed', 'created_at')
    search_fields = ('space__name', 'customer__name')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'payment_number', 'customer', 'invoice', 'payment_method', 'status', 'amount', 'payment_date', 'created_at')
    list_filter = ('payment_method', 'status', 'payment_date', 'created_at')
    search_fields = ('payment_number', 'transaction_id', 'customer__name', 'invoice__invoice_number')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'created_at'
