from rest_framework import viewsets, permissions, status, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.db.models import Sum, Count, Avg
from datetime import date, timedelta
from .models import Invoice, InvoiceItem, RecurringBilling, UtilityUsage, UtilityAllocation, Payment
from .serializers import (
    InvoiceSerializer, InvoiceCreateSerializer, InvoiceItemSerializer,
    RecurringBillingSerializer, UtilityUsageSerializer, UtilityAllocationSerializer,
    PaymentSerializer, PaymentCreateSerializer, InvoicePaymentSerializer,
    RecurringBillingActionSerializer
)


class IsTenantMemberOrSuperUser(permissions.BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated
    
    def has_object_permission(self, request, view, obj):
        if request.user.is_superuser:
            return True
        if hasattr(obj, 'get_tenant'):
            return obj.get_tenant() == request.user.tenant
        return False


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.all()
    serializer_class = InvoiceSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['customer', 'invoice_type', 'status', 'issue_date', 'due_date']
    search_fields = ['invoice_number', 'customer__name', 'invoice_to_name', 'notes']
    ordering_fields = ['invoice_number', 'issue_date', 'due_date', 'total_amount', 'created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def get_serializer_class(self):
        if self.action == 'create':
            return InvoiceCreateSerializer
        return InvoiceSerializer
    
    def perform_create(self, serializer):
        if self.request.user.tenant:
            serializer.save(tenant=self.request.user.tenant, created_by=self.request.user)
        else:
            serializer.save(created_by=self.request.user)
    
    @action(detail=True, methods=['post'])
    def send(self, request, pk=None):
        invoice = self.get_object()
        
        if invoice.status not in [Invoice.STATUS_DRAFT, Invoice.STATUS_PENDING]:
            return Response({'error': '只能发送草稿或待发送状态的发票'}, status=status.HTTP_400_BAD_REQUEST)
        
        invoice.status = Invoice.STATUS_SENT
        invoice.sent_at = timezone.now()
        invoice.sent_by = request.user
        invoice.save()
        
        serializer = self.get_serializer(invoice)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    void(self, request, pk=None):
        invoice = self.get_object()
        
        if invoice.status in [Invoice.STATUS_PAID, Invoice.STATUS_CANCELLED, Invoice.STATUS_REFUNDED]:
            return Response({'error': '无法作废此发票'}, status=status.HTTP_400_BAD_REQUEST)
        
        invoice.status = Invoice.STATUS_CANCELLED
        invoice.save()
        
        serializer = self.get_serializer(invoice)
        return Response(serializer.data)
    
    @action(detail=True, methods=['post'])
    def record_payment(self, request, pk=None):
        invoice = self.get_object()
        serializer = InvoicePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        if invoice.status in [Invoice.STATUS_CANCELLED, Invoice.STATUS_REFUNDED]:
            return Response({'error': '无法为此发票记录支付'}, status=status.HTTP_400_BAD_REQUEST)
        
        amount = serializer.validated_data['amount']
        
        if amount > invoice.balance_amount:
            return Response({'error': f'支付金额不能超过剩余金额 {invoice.balance_amount}'}, status=status.HTTP_400_BAD_REQUEST)
        
        payment = Payment.objects.create(
            tenant=invoice.tenant,
            customer=invoice.customer,
            invoice=invoice,
            amount=amount,
            payment_method=serializer.validated_data['payment_method'],
            transaction_id=serializer.validated_data.get('transaction_id', ''),
            notes=serializer.validated_data.get('notes', ''),
            status=Payment.PAYMENT_STATUS_COMPLETED,
            created_by=request.user
        )
        
        invoice.paid_amount += amount
        invoice.calculate_amounts()
        invoice.save()
        
        return Response({
            'payment': PaymentSerializer(payment).data,
            'invoice': InvoiceSerializer(invoice).data
        })
    
    @action(detail=False, methods=['get'])
    def overdue(self, request):
        today = date.today()
        queryset = self.get_queryset().filter(
            status__in=[Invoice.STATUS_SENT, Invoice.STATUS_PARTIAL],
            due_date__lt=today
        ).order_by('due_date')
        
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        queryset = self.get_queryset()
        today = date.today()
        this_month_start = date(today.year, today.month, 1)
        
        total_count = queryset.count()
        total_amount = queryset.aggregate(total=Sum('total_amount'))['total'] or 0
        paid_amount = queryset.aggregate(total=Sum('paid_amount'))['total'] or 0
        
        this_month_invoices = queryset.filter(created_at__date__gte=this_month_start)
        this_month_count = this_month_invoices.count()
        this_month_amount = this_month_invoices.aggregate(total=Sum('total_amount'))['total'] or 0
        
        overdue_invoices = queryset.filter(
            status__in=[Invoice.STATUS_SENT, Invoice.STATUS_PARTIAL],
            due_date__lt=today
        )
        overdue_count = overdue_invoices.count()
        overdue_amount = overdue_invoices.aggregate(total=Sum('balance_amount'))['total'] or 0
        
        by_status = {}
        for status_code, status_name in Invoice.STATUS_CHOICES:
            count = queryset.filter(status=status_code).count()
            if count > 0:
                by_status[status_code] = {
                    'name': status_name,
                    'count': count,
                    'amount': queryset.filter(status=status_code).aggregate(total=Sum('total_amount'))['total'] or 0
                }
        
        return Response({
            'total': {
                'count': total_count,
                'amount': total_amount,
                'paid_amount': paid_amount,
                'outstanding_amount': total_amount - paid_amount
            },
            'this_month': {
                'count': this_month_count,
                'amount': this_month_amount
            },
            'overdue': {
                'count': overdue_count,
                'amount': overdue_amount
            },
            'by_status': by_status
        })


class InvoiceItemViewSet(viewsets.ModelViewSet):
    queryset = InvoiceItem.objects.all()
    serializer_class = InvoiceItemSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['invoice', 'item_type', 'space']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(invoice__tenant=self.request.user.tenant)
        return queryset.none()


class RecurringBillingViewSet(viewsets.ModelViewSet):
    queryset = RecurringBilling.objects.all()
    serializer_class = RecurringBillingSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['customer', 'space', 'status', 'frequency']
    ordering_fields = ['start_date', 'next_billing_date', 'amount', 'created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def perform_create(self, serializer):
        if self.request.user.tenant:
            serializer.save(tenant=self.request.user.tenant, created_by=self.request.user)
        else:
            serializer.save(created_by=self.request.user)
    
    @action(detail=True, methods=['post'])
    def action(self, request, pk=None):
        recurring = self.get_object()
        serializer = RecurringBillingActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        action = serializer.validated_data['action']
        
        if action == 'pause':
            if recurring.status != RecurringBilling.STATUS_ACTIVE:
                return Response({'error': '只能暂停活跃状态的周期性账单'}, status=status.HTTP_400_BAD_REQUEST)
            recurring.status = RecurringBilling.STATUS_PAUSED
        
        elif action == 'resume':
            if recurring.status != RecurringBilling.STATUS_PAUSED:
                return Response({'error': '只能恢复暂停状态的周期性账单'}, status=status.HTTP_400_BAD_REQUEST)
            recurring.status = RecurringBilling.STATUS_ACTIVE
        
        elif action == 'cancel':
            if recurring.status in [RecurringBilling.STATUS_CANCELLED, RecurringBilling.STATUS_COMPLETED]:
                return Response({'error': '无法取消此周期性账单'}, status=status.HTTP_400_BAD_REQUEST)
            recurring.status = RecurringBilling.STATUS_CANCELLED
        
        recurring.save()
        
        return Response(RecurringBillingSerializer(recurring).data)
    
    @action(detail=False, methods=['get'])
    def due_today(self, request):
        today = date.today()
        queryset = self.get_queryset().filter(
            status=RecurringBilling.STATUS_ACTIVE,
            next_billing_date=today
        )
        
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        queryset = self.get_queryset()
        
        active_count = queryset.filter(status=RecurringBilling.STATUS_ACTIVE).count()
        paused_count = queryset.filter(status=RecurringBilling.STATUS_PAUSED).count()
        cancelled_count = queryset.filter(status=RecurringBilling.STATUS_CANCELLED).count()
        completed_count = queryset.filter(status=RecurringBilling.STATUS_COMPLETED).count()
        
        total_amount = queryset.filter(status=RecurringBilling.STATUS_ACTIVE).aggregate(
            total=Sum('amount')
        )['total'] or 0
        
        return Response({
            'total': queryset.count(),
            'active': active_count,
            'paused': paused_count,
            'cancelled': cancelled_count,
            'completed': completed_count,
            'active_total_amount': total_amount
        })


class UtilityUsageViewSet(viewsets.ModelViewSet):
    queryset = UtilityUsage.objects.all()
    serializer_class = UtilityUsageSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter]
    filterset_fields = ['space', 'customer', 'utility_type', 'is_billed', 'reading_date']
    ordering_fields = ['reading_date', 'usage_amount', 'total_amount', 'created_at']
    ordering = ['-reading_date']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def perform_create(self, serializer):
        if self.request.user.tenant:
            serializer.save(tenant=self.request.user.tenant, recorded_by=self.request.user)
        else:
            serializer.save(recorded_by=self.request.user)
    
    @action(detail=False, methods=['get'])
    def unbilled(self, request):
        queryset = self.get_queryset().filter(is_billed=False)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class UtilityAllocationViewSet(viewsets.ModelViewSet):
    queryset = UtilityAllocation.objects.all()
    serializer_class = UtilityAllocationSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend]
    filterset_fields = ['space', 'customer', 'utility_type', 'allocation_method', 'is_billed']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated, IsTenantMemberOrSuperUser]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ['customer', 'invoice', 'payment_method', 'status', 'payment_date']
    search_fields = ['payment_number', 'transaction_id', 'customer__name', 'invoice__invoice_number']
    ordering_fields = ['payment_date', 'amount', 'created_at']
    ordering = ['-created_at']
    
    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_superuser:
            return queryset
        if self.request.user.tenant:
            return queryset.filter(tenant=self.request.user.tenant)
        return queryset.none()
    
    def get_serializer_class(self):
        if self.action == 'create':
            return PaymentCreateSerializer
        return PaymentSerializer
    
    def perform_create(self, serializer):
        if self.request.user.tenant:
            serializer.save(tenant=self.request.user.tenant, created_by=self.request.user)
        else:
            serializer.save(created_by=self.request.user)
    
    @action(detail=True, methods=['post'])
    def refund(self, request, pk=None):
        payment = self.get_object()
        
        if payment.status not in [Payment.PAYMENT_STATUS_COMPLETED, Payment.PAYMENT_STATUS_PARTIAL_REFUND]:
            return Response({'error': '只能退款已完成的支付'}, status=status.HTTP_400_BAD_REQUEST)
        
        refund_amount = request.data.get('refund_amount')
        if not refund_amount:
            return Response({'error': '请提供退款金额'}, status=status.HTTP_400_BAD_REQUEST)
        
        refund_amount = float(refund_amount)
        max_refund = payment.amount - payment.refund_amount
        
        if refund_amount > max_refund:
            return Response({'error': f'退款金额不能超过可退款金额 {max_refund}'}, status=status.HTTP_400_BAD_REQUEST)
        
        payment.refund_amount += refund_amount
        
        if payment.refund_amount >= payment.amount:
            payment.status = Payment.PAYMENT_STATUS_REFUNDED
        else:
            payment.status = Payment.PAYMENT_STATUS_PARTIAL_REFUND
        
        payment.save()
        
        return Response(PaymentSerializer(payment).data)
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        queryset = self.get_queryset()
        today = date.today()
        this_month_start = date(today.year, today.month, 1)
        
        total_count = queryset.filter(status=Payment.PAYMENT_STATUS_COMPLETED).count()
        total_amount = queryset.filter(status=Payment.PAYMENT_STATUS_COMPLETED).aggregate(
            total=Sum('amount')
        )['total'] or 0
        
        this_month_payments = queryset.filter(
            status=Payment.PAYMENT_STATUS_COMPLETED,
            payment_date__date__gte=this_month_start
        )
        this_month_count = this_month_payments.count()
        this_month_amount = this_month_payments.aggregate(total=Sum('amount'))['total'] or 0
        
        refunded_amount = queryset.filter(
            status__in=[Payment.PAYMENT_STATUS_REFUNDED, Payment.PAYMENT_STATUS_PARTIAL_REFUND]
        ).aggregate(total=Sum('refund_amount'))['total'] or 0
        
        by_method = {}
        for method_code, method_name in Payment.PAYMENT_METHOD_CHOICES:
            count = queryset.filter(payment_method=method_code, status=Payment.PAYMENT_STATUS_COMPLETED).count()
            if count > 0:
                amount = queryset.filter(
                    payment_method=method_code, 
                    status=Payment.PAYMENT_STATUS_COMPLETED
                ).aggregate(total=Sum('amount'))['total'] or 0
                by_method[method_code] = {
                    'name': method_name,
                    'count': count,
                    'amount': amount
                }
        
        return Response({
            'total': {
                'count': total_count,
                'amount': total_amount
            },
            'this_month': {
                'count': this_month_count,
                'amount': this_month_amount
            },
            'refunded': {
                'amount': refunded_amount
            },
            'by_method': by_method
        })
