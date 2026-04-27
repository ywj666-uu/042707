from rest_framework import serializers
from .models import Invoice, InvoiceItem, RecurringBilling, UtilityUsage, UtilityAllocation, Payment
from apps.customers.serializers import CustomerSerializer
from apps.spaces.serializers import SpaceSerializer


class PaymentSerializer(serializers.ModelSerializer):
    payment_method_display = serializers.CharField(source='get_payment_method_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    invoice_number = serializers.CharField(source='invoice.invoice_number', read_only=True)
    
    class Meta:
        model = Payment
        fields = [
            'id', 'tenant', 'customer', 'customer_name', 'invoice', 'invoice_number',
            'payment_number', 'transaction_id',
            'payment_method', 'payment_method_display',
            'status', 'status_display',
            'amount', 'currency', 'refund_amount',
            'payment_date',
            'bank_name', 'bank_account', 'bank_account_name',
            'notes', 'receipt_url',
            'created_by',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'payment_number', 'created_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class InvoiceItemSerializer(serializers.ModelSerializer):
    item_type_display = serializers.CharField(source='get_item_type_display', read_only=True)
    
    class Meta:
        model = InvoiceItem
        fields = [
            'id', 'invoice', 'booking', 'space',
            'item_type', 'item_type_display',
            'description', 'quantity', 'unit', 'unit_price',
            'discount_rate', 'line_total',
            'notes',
            'billing_period_start', 'billing_period_end',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'line_total', 'created_at', 'updated_at']


class InvoiceSerializer(serializers.ModelSerializer):
    invoice_type_display = serializers.CharField(source='get_invoice_type_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_detail = CustomerSerializer(source='customer', read_only=True)
    items = InvoiceItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    
    class Meta:
        model = Invoice
        fields = [
            'id', 'invoice_number', 'tenant', 'customer', 'customer_detail',
            'invoice_type', 'invoice_type_display',
            'status', 'status_display',
            'issue_date', 'due_date', 'paid_date',
            'billing_period_start', 'billing_period_end',
            'subtotal', 'tax_rate', 'tax_amount', 'discount_amount',
            'total_amount', 'paid_amount', 'balance_amount',
            'currency', 'payment_terms', 'notes',
            'invoice_to_name', 'invoice_to_address', 'invoice_to_tax_id',
            'invoice_to_contact', 'invoice_to_phone', 'invoice_to_email',
            'parent_invoice', 'recurring_billing',
            'sent_at', 'sent_by',
            'created_by',
            'items', 'payments',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'invoice_number', 'subtotal', 'tax_amount', 'total_amount',
            'balance_amount', 'sent_at', 'sent_by', 'created_by',
            'created_at', 'updated_at'
        ]
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class InvoiceCreateSerializer(serializers.ModelSerializer):
    items = InvoiceItemSerializer(many=True, write_only=True)
    
    class Meta:
        model = Invoice
        fields = [
            'customer', 'invoice_type', 'status',
            'issue_date', 'due_date',
            'billing_period_start', 'billing_period_end',
            'tax_rate', 'discount_amount',
            'currency', 'payment_terms', 'notes',
            'invoice_to_name', 'invoice_to_address', 'invoice_to_tax_id',
            'invoice_to_contact', 'invoice_to_phone', 'invoice_to_email',
            'recurring_billing',
            'items'
        ]
    
    def create(self, validated_data):
        items_data = validated_data.pop('items', [])
        validated_data['created_by'] = self.context['request'].user
        invoice = super().create(validated_data)
        
        for item_data in items_data:
            InvoiceItem.objects.create(invoice=invoice, **item_data)
        
        invoice.calculate_amounts()
        invoice.save()
        
        return invoice


class RecurringBillingSerializer(serializers.ModelSerializer):
    frequency_display = serializers.CharField(source='get_frequency_display', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    
    class Meta:
        model = RecurringBilling
        fields = [
            'id', 'tenant', 'customer', 'customer_name', 'space', 'space_name',
            'reference', 'description',
            'status', 'status_display',
            'frequency', 'frequency_display',
            'start_date', 'end_date', 'next_billing_date', 'last_billing_date',
            'billing_day_of_month', 'billing_day_of_week',
            'amount', 'tax_rate', 'currency',
            'auto_invoice', 'auto_send', 'auto_charge',
            'payment_method', 'payment_terms_days',
            'total_cycles', 'completed_cycles',
            'notes',
            'created_by',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'next_billing_date', 'last_billing_date', 'completed_cycles', 'created_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        return super().create(validated_data)


class UtilityUsageSerializer(serializers.ModelSerializer):
    utility_type_display = serializers.CharField(source='get_utility_type_display', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    invoice_number = serializers.CharField(source='invoice.invoice_number', read_only=True)
    
    class Meta:
        model = UtilityUsage
        fields = [
            'id', 'tenant', 'space', 'space_name', 'customer', 'customer_name',
            'utility_type', 'utility_type_display',
            'previous_reading', 'current_reading', 'usage_amount',
            'unit', 'unit_price',
            'reading_date', 'billing_period_start', 'billing_period_end',
            'total_amount', 'tax_amount', 'tax_rate',
            'invoice', 'invoice_number', 'is_billed',
            'notes',
            'recorded_by',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'usage_amount', 'total_amount', 'tax_amount', 'is_billed', 'recorded_by', 'created_at', 'updated_at']
    
    def create(self, validated_data):
        validated_data['recorded_by'] = self.context['request'].user
        return super().create(validated_data)


class UtilityAllocationSerializer(serializers.ModelSerializer):
    utility_type_display = serializers.CharField(source='get_utility_type_display', read_only=True)
    allocation_method_display = serializers.CharField(source='get_allocation_method_display', read_only=True)
    space_name = serializers.CharField(source='space.name', read_only=True)
    customer_name = serializers.CharField(source='customer.name', read_only=True)
    invoice_number = serializers.CharField(source='invoice.invoice_number', read_only=True)
    
    class Meta:
        model = UtilityAllocation
        fields = [
            'id', 'tenant', 'space', 'space_name', 'customer', 'customer_name',
            'utility_type', 'utility_type_display',
            'allocation_method', 'allocation_method_display',
            'billing_period_start', 'billing_period_end',
            'total_usage', 'allocated_usage',
            'total_amount', 'allocated_amount',
            'allocation_ratio',
            'invoice', 'invoice_number', 'invoice_item', 'is_billed',
            'notes',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'is_billed', 'created_at', 'updated_at']


class PaymentCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            'customer', 'invoice',
            'transaction_id',
            'payment_method',
            'amount', 'currency',
            'payment_date',
            'bank_name', 'bank_account', 'bank_account_name',
            'notes', 'receipt_url'
        ]
    
    def create(self, validated_data):
        validated_data['created_by'] = self.context['request'].user
        validated_data['status'] = Payment.PAYMENT_STATUS_COMPLETED
        return super().create(validated_data)


class InvoicePaymentSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=15, decimal_places=2, min_value=0)
    payment_method = serializers.ChoiceField(choices=Payment.PAYMENT_METHOD_CHOICES)
    transaction_id = serializers.CharField(required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)


class RecurringBillingActionSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=['pause', 'resume', 'cancel'])
    notes = serializers.CharField(required=False, allow_blank=True)
