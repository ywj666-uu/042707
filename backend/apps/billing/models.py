from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.core.validators import MinValueValidator
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta
from apps.customers.models import Customer
from apps.bookings.models import Booking
from apps.spaces.models import Space


class Invoice(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PENDING = 'pending'
    STATUS_SENT = 'sent'
    STATUS_PAID = 'paid'
    STATUS_PARTIAL = 'partial'
    STATUS_OVERDUE = 'overdue'
    STATUS_CANCELLED = 'cancelled'
    STATUS_REFUNDED = 'refunded'
    
    STATUS_CHOICES = [
        (STATUS_DRAFT, '草稿'),
        (STATUS_PENDING, '待发送'),
        (STATUS_SENT, '已发送'),
        (STATUS_PAID, '已支付'),
        (STATUS_PARTIAL, '部分支付'),
        (STATUS_OVERDUE, '已逾期'),
        (STATUS_CANCELLED, '已取消'),
        (STATUS_REFUNDED, '已退款'),
    ]
    
    INVOICE_TYPE_STANDARD = 'standard'
    INVOICE_TYPE_RECURRING = 'recurring'
    INVOICE_TYPE_UTILITY = 'utility'
    INVOICE_TYPE_DEPOSIT = 'deposit'
    INVOICE_TYPE_CREDIT = 'credit'
    
    INVOICE_TYPE_CHOICES = [
        (INVOICE_TYPE_STANDARD, '标准发票'),
        (INVOICE_TYPE_RECURRING, '周期性发票'),
        (INVOICE_TYPE_UTILITY, '水电发票'),
        (INVOICE_TYPE_DEPOSIT, '押金发票'),
        (INVOICE_TYPE_CREDIT, '贷项发票'),
    ]
    
    invoice_number = models.CharField(_('发票编号'), max_length=50, unique=True, blank=True, null=True)
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='invoices', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='invoices', verbose_name=_('客户'), blank=True, null=True)
    
    invoice_type = models.CharField(_('发票类型'), max_length=20, choices=INVOICE_TYPE_CHOICES, default=INVOICE_TYPE_STANDARD)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    
    issue_date = models.DateField(_('开具日期'), blank=True, null=True)
    due_date = models.DateField(_('到期日期'), blank=True, null=True)
    paid_date = models.DateField(_('支付日期'), blank=True, null=True)
    
    billing_period_start = models.DateField(_('计费周期开始'), blank=True, null=True)
    billing_period_end = models.DateField(_('计费周期结束'), blank=True, null=True)
    
    subtotal = models.DecimalField(_('小计'), max_digits=15, decimal_places=2, default=0)
    tax_rate = models.DecimalField(_('税率(%)'), max_digits=5, decimal_places=2, default=0)
    tax_amount = models.DecimalField(_('税额'), max_digits=15, decimal_places=2, default=0)
    discount_amount = models.DecimalField(_('折扣金额'), max_digits=15, decimal_places=2, default=0)
    total_amount = models.DecimalField(_('总金额'), max_digits=15, decimal_places=2, default=0)
    paid_amount = models.DecimalField(_('已支付金额'), max_digits=15, decimal_places=2, default=0)
    balance_amount = models.DecimalField(_('剩余金额'), max_digits=15, decimal_places=2, default=0)
    
    currency = models.CharField(_('货币'), max_length=10, default='CNY')
    payment_terms = models.TextField(_('付款条款'), blank=True, null=True)
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    invoice_to_name = models.CharField(_('发票抬头'), max_length=200, blank=True, null=True)
    invoice_to_address = models.TextField(_('发票地址'), blank=True, null=True)
    invoice_to_tax_id = models.CharField(_('发票税号'), max_length=50, blank=True, null=True)
    invoice_to_contact = models.CharField(_('发票联系人'), max_length=100, blank=True, null=True)
    invoice_to_phone = models.CharField(_('发票联系电话'), max_length=20, blank=True, null=True)
    invoice_to_email = models.EmailField(_('发票联系邮箱'), blank=True, null=True)
    
    parent_invoice = models.ForeignKey('self', on_delete=models.SET_NULL, related_name='child_invoices', verbose_name=_('父发票'), blank=True, null=True)
    recurring_billing = models.ForeignKey('RecurringBilling', on_delete=models.SET_NULL, related_name='invoices', verbose_name=_('周期性账单'), blank=True, null=True)
    
    sent_at = models.DateTimeField(_('发送时间'), blank=True, null=True)
    sent_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='sent_invoices',
        verbose_name=_('发送人'),
        blank=True,
        null=True
    )
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_invoices',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('发票')
        verbose_name_plural = _('发票')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['invoice_number']),
            models.Index(fields=['status', 'due_date']),
            models.Index(fields=['customer', 'created_at']),
        ]
    
    def __str__(self):
        return self.invoice_number or f"Invoice-{self.id}"
    
    def get_tenant(self):
        return self.tenant
    
    def save(self, *args, **kwargs):
        if not self.invoice_number:
            from datetime import datetime
            today = datetime.now()
            count = Invoice.objects.filter(
                created_at__year=today.year,
                created_at__month=today.month
            ).count() + 1
            self.invoice_number = f"INV{today.strftime('%Y%m')}{count:05d}"
        
        if self.customer:
            if not self.invoice_to_name:
                self.invoice_to_name = self.customer.name
            if not self.invoice_to_tax_id:
                self.invoice_to_tax_id = self.customer.tax_id
            if not self.invoice_to_address:
                self.invoice_to_address = self.customer.registered_address
        
        self.calculate_amounts()
        
        if self.status in [self.STATUS_PAID, self.STATUS_PARTIAL] and not self.paid_date:
            if self.paid_amount > 0:
                self.paid_date = date.today()
        
        super().save(*args, **kwargs)
    
    def calculate_amounts(self):
        items = self.items.all() if self.pk else []
        
        self.subtotal = sum(item.line_total for item in items) if items else self.subtotal
        
        self.tax_amount = (self.subtotal - self.discount_amount) * self.tax_rate / 100 if self.tax_rate > 0 else 0
        
        self.total_amount = self.subtotal - self.discount_amount + self.tax_amount
        
        self.balance_amount = self.total_amount - self.paid_amount
        
        if self.balance_amount <= 0 and self.paid_amount > 0:
            self.status = self.STATUS_PAID
        elif self.paid_amount > 0 and self.balance_amount > 0:
            self.status = self.STATUS_PARTIAL
        
        if self.due_date and date.today() > self.due_date and self.status not in [self.STATUS_PAID, self.STATUS_CANCELLED, self.STATUS_REFUNDED]:
            self.status = self.STATUS_OVERDUE


class InvoiceItem(models.Model):
    ITEM_TYPE_SPACE_RENTAL = 'space_rental'
    ITEM_TYPE_MEETING_ROOM = 'meeting_room'
    ITEM_TYPE_UTILITY_WATER = 'utility_water'
    ITEM_TYPE_UTILITY_ELECTRICITY = 'utility_electricity'
    ITEM_TYPE_SERVICE = 'service'
    ITEM_TYPE_DEPOSIT = 'deposit'
    ITEM_TYPE_DISCOUNT = 'discount'
    ITEM_TYPE_OTHER = 'other'
    
    ITEM_TYPE_CHOICES = [
        (ITEM_TYPE_SPACE_RENTAL, '空间租赁'),
        (ITEM_TYPE_MEETING_ROOM, '会议室'),
        (ITEM_TYPE_UTILITY_WATER, '水费'),
        (ITEM_TYPE_UTILITY_ELECTRICITY, '电费'),
        (ITEM_TYPE_SERVICE, '服务费'),
        (ITEM_TYPE_DEPOSIT, '押金'),
        (ITEM_TYPE_DISCOUNT, '折扣'),
        (ITEM_TYPE_OTHER, '其他'),
    ]
    
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='items', verbose_name=_('发票'))
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, related_name='invoice_items', verbose_name=_('预订'), blank=True, null=True)
    space = models.ForeignKey(Space, on_delete=models.SET_NULL, related_name='invoice_items', verbose_name=_('空间'), blank=True, null=True)
    
    item_type = models.CharField(_('项目类型'), max_length=30, choices=ITEM_TYPE_CHOICES, default=ITEM_TYPE_SPACE_RENTAL)
    description = models.CharField(_('描述'), max_length=500)
    quantity = models.DecimalField(_('数量'), max_digits=10, decimal_places=2, default=1, validators=[MinValueValidator(0)])
    unit = models.CharField(_('单位'), max_length=20, default='项')
    unit_price = models.DecimalField(_('单价'), max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    discount_rate = models.DecimalField(_('折扣率(%)'), max_digits=5, decimal_places=2, default=0)
    line_total = models.DecimalField(_('小计'), max_digits=15, decimal_places=2, default=0)
    
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    billing_period_start = models.DateField(_('计费周期开始'), blank=True, null=True)
    billing_period_end = models.DateField(_('计费周期结束'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('发票项目')
        verbose_name_plural = _('发票项目')
        ordering = ['id']
    
    def __str__(self):
        return f"{self.description} - {self.line_total}"
    
    def save(self, *args, **kwargs):
        if self.unit_price and self.quantity:
            discount_amount = self.unit_price * self.quantity * self.discount_rate / 100 if self.discount_rate > 0 else 0
            self.line_total = self.unit_price * self.quantity - discount_amount
        
        super().save(*args, **kwargs)
        
        if self.invoice:
            self.invoice.calculate_amounts()
            self.invoice.save()


class RecurringBilling(models.Model):
    FREQUENCY_DAILY = 'daily'
    FREQUENCY_WEEKLY = 'weekly'
    FREQUENCY_BIWEEKLY = 'biweekly'
    FREQUENCY_MONTHLY = 'monthly'
    FREQUENCY_QUARTERLY = 'quarterly'
    FREQUENCY_SEMIANNUALLY = 'semiannually'
    FREQUENCY_YEARLY = 'yearly'
    
    FREQUENCY_CHOICES = [
        (FREQUENCY_DAILY, '每天'),
        (FREQUENCY_WEEKLY, '每周'),
        (FREQUENCY_BIWEEKLY, '每两周'),
        (FREQUENCY_MONTHLY, '每月'),
        (FREQUENCY_QUARTERLY, '每季度'),
        (FREQUENCY_SEMIANNUALLY, '每半年'),
        (FREQUENCY_YEARLY, '每年'),
    ]
    
    STATUS_ACTIVE = 'active'
    STATUS_PAUSED = 'paused'
    STATUS_CANCELLED = 'cancelled'
    STATUS_COMPLETED = 'completed'
    
    STATUS_CHOICES = [
        (STATUS_ACTIVE, '活跃'),
        (STATUS_PAUSED, '暂停'),
        (STATUS_CANCELLED, '已取消'),
        (STATUS_COMPLETED, '已完成'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='recurring_billings', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='recurring_billings', verbose_name=_('客户'), blank=True, null=True)
    space = models.ForeignKey(Space, on_delete=models.SET_NULL, related_name='recurring_billings', verbose_name=_('空间'), blank=True, null=True)
    
    reference = models.CharField(_('参考编号'), max_length=100, blank=True, null=True)
    description = models.TextField(_('描述'), blank=True, null=True)
    
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    frequency = models.CharField(_('频率'), max_length=20, choices=FREQUENCY_CHOICES, default=FREQUENCY_MONTHLY)
    
    start_date = models.DateField(_('开始日期'))
    end_date = models.DateField(_('结束日期'), blank=True, null=True)
    next_billing_date = models.DateField(_('下次计费日期'), blank=True, null=True)
    last_billing_date = models.DateField(_('上次计费日期'), blank=True, null=True)
    
    billing_day_of_month = models.IntegerField(_('每月计费日'), default=1, blank=True, null=True)
    billing_day_of_week = models.IntegerField(_('每周计费日'), default=1, blank=True, null=True)
    
    amount = models.DecimalField(_('金额'), max_digits=12, decimal_places=2, default=0)
    tax_rate = models.DecimalField(_('税率(%)'), max_digits=5, decimal_places=2, default=0)
    currency = models.CharField(_('货币'), max_length=10, default='CNY')
    
    auto_invoice = models.BooleanField(_('自动生成发票'), default=True)
    auto_send = models.BooleanField(_('自动发送'), default=False)
    auto_charge = models.BooleanField(_('自动扣款'), default=False)
    
    payment_method = models.CharField(_('支付方式'), max_length=50, blank=True, null=True)
    payment_terms_days = models.IntegerField(_('付款期限(天)'), default=15)
    
    total_cycles = models.IntegerField(_('总周期数'), blank=True, null=True)
    completed_cycles = models.IntegerField(_('已完成周期数'), default=0)
    
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_recurring_billings',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('周期性账单')
        verbose_name_plural = _('周期性账单')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.reference or self.id} - {self.customer.name if self.customer else 'N/A'}"
    
    def get_tenant(self):
        return self.tenant
    
    def save(self, *args, **kwargs):
        if not self.next_billing_date:
            self.next_billing_date = self.start_date
        
        if self.total_cycles and self.completed_cycles >= self.total_cycles:
            self.status = self.STATUS_COMPLETED
        
        if self.end_date and date.today() > self.end_date:
            self.status = self.STATUS_COMPLETED
        
        super().save(*args, **kwargs)
    
    def calculate_next_billing_date(self):
        if not self.last_billing_date:
            return self.start_date
        
        current = self.last_billing_date
        
        if self.frequency == self.FREQUENCY_DAILY:
            return current + timedelta(days=1)
        elif self.frequency == self.FREQUENCY_WEEKLY:
            return current + timedelta(weeks=1)
        elif self.frequency == self.FREQUENCY_BIWEEKLY:
            return current + timedelta(weeks=2)
        elif self.frequency == self.FREQUENCY_MONTHLY:
            return current + relativedelta(months=1)
        elif self.frequency == self.FREQUENCY_QUARTERLY:
            return current + relativedelta(months=3)
        elif self.frequency == self.FREQUENCY_SEMIANNUALLY:
            return current + relativedelta(months=6)
        elif self.frequency == self.FREQUENCY_YEARLY:
            return current + relativedelta(years=1)
        
        return current


class UtilityUsage(models.Model):
    UTILITY_TYPE_WATER = 'water'
    UTILITY_TYPE_ELECTRICITY = 'electricity'
    UTILITY_TYPE_GAS = 'gas'
    
    UTILITY_TYPE_CHOICES = [
        (UTILITY_TYPE_WATER, '水'),
        (UTILITY_TYPE_ELECTRICITY, '电'),
        (UTILITY_TYPE_GAS, '燃气'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='utility_usages', verbose_name=_('租户'))
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='utility_usages', verbose_name=_('空间'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='utility_usages', verbose_name=_('客户'), blank=True, null=True)
    
    utility_type = models.CharField(_('类型'), max_length=20, choices=UTILITY_TYPE_CHOICES)
    
    previous_reading = models.DecimalField(_('上期读数'), max_digits=15, decimal_places=2, default=0)
    current_reading = models.DecimalField(_('本期读数'), max_digits=15, decimal_places=2, default=0)
    usage_amount = models.DecimalField(_('用量'), max_digits=15, decimal_places=2, default=0)
    
    unit = models.CharField(_('单位'), max_length=20, default='度')
    unit_price = models.DecimalField(_('单价'), max_digits=10, decimal_places=4, default=0)
    
    reading_date = models.DateField(_('抄表日期'))
    billing_period_start = models.DateField(_('计费周期开始'), blank=True, null=True)
    billing_period_end = models.DateField(_('计费周期结束'), blank=True, null=True)
    
    total_amount = models.DecimalField(_('费用'), max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(_('税额'), max_digits=12, decimal_places=2, default=0)
    tax_rate = models.DecimalField(_('税率(%)'), max_digits=5, decimal_places=2, default=0)
    
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, related_name='utility_usages', verbose_name=_('发票'), blank=True, null=True)
    is_billed = models.BooleanField(_('是否已计费'), default=False)
    
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='recorded_utility_usages',
        verbose_name=_('记录人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('水电用量')
        verbose_name_plural = _('水电用量')
        ordering = ['-reading_date']
    
    def __str__(self):
        return f"{self.get_utility_type_display()} - {self.space.name} - {self.reading_date}"
    
    def get_tenant(self):
        return self.tenant
    
    def save(self, *args, **kwargs):
        if self.current_reading and self.previous_reading:
            self.usage_amount = self.current_reading - self.previous_reading
        
        if self.usage_amount and self.unit_price:
            self.total_amount = self.usage_amount * self.unit_price
        
        if self.total_amount and self.tax_rate:
            self.tax_amount = self.total_amount * self.tax_rate / 100
        
        super().save(*args, **kwargs)


class UtilityAllocation(models.Model):
    ALLOCATION_METHOD_EQUAL = 'equal'
    ALLOCATION_METHOD_AREA = 'area'
    ALLOCATION_METHOD_OCCUPANCY = 'occupancy'
    ALLOCATION_METHOD_USAGE = 'usage'
    ALLOCATION_METHOD_MANUAL = 'manual'
    
    ALLOCATION_METHOD_CHOICES = [
        (ALLOCATION_METHOD_EQUAL, '平均分摊'),
        (ALLOCATION_METHOD_AREA, '按面积分摊'),
        (ALLOCATION_METHOD_OCCUPANCY, '按使用时间分摊'),
        (ALLOCATION_METHOD_USAGE, '按实际用量分摊'),
        (ALLOCATION_METHOD_MANUAL, '手动分摊'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='utility_allocations', verbose_name=_('租户'))
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='utility_allocations', verbose_name=_('空间'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='utility_allocations', verbose_name=_('客户'), blank=True, null=True)
    
    utility_type = models.CharField(_('类型'), max_length=20, choices=UtilityUsage.UTILITY_TYPE_CHOICES)
    allocation_method = models.CharField(_('分摊方式'), max_length=20, choices=ALLOCATION_METHOD_CHOICES, default=ALLOCATION_METHOD_AREA)
    
    billing_period_start = models.DateField(_('计费周期开始'))
    billing_period_end = models.DateField(_('计费周期结束'))
    
    total_usage = models.DecimalField(_('总用量'), max_digits=15, decimal_places=2, default=0)
    allocated_usage = models.DecimalField(_('分摊用量'), max_digits=15, decimal_places=2, default=0)
    
    total_amount = models.DecimalField(_('总费用'), max_digits=12, decimal_places=2, default=0)
    allocated_amount = models.DecimalField(_('分摊费用'), max_digits=12, decimal_places=2, default=0)
    
    allocation_ratio = models.DecimalField(_('分摊比例(%)'), max_digits=8, decimal_places=4, default=0)
    
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, related_name='utility_allocations', verbose_name=_('发票'), blank=True, null=True)
    invoice_item = models.ForeignKey(InvoiceItem, on_delete=models.SET_NULL, related_name='utility_allocations', verbose_name=_('发票项目'), blank=True, null=True)
    is_billed = models.BooleanField(_('是否已计费'), default=False)
    
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('水电分摊')
        verbose_name_plural = _('水电分摊')
        ordering = ['-billing_period_end']
    
    def __str__(self):
        return f"{self.get_utility_type_display()} - {self.space.name} - {self.allocated_amount}"
    
    def get_tenant(self):
        return self.tenant


class Payment(models.Model):
    PAYMENT_METHOD_CASH = 'cash'
    PAYMENT_METHOD_BANK_TRANSFER = 'bank_transfer'
    PAYMENT_METHOD_ALIPAY = 'alipay'
    PAYMENT_METHOD_WECHAT = 'wechat'
    PAYMENT_METHOD_CREDIT_CARD = 'credit_card'
    PAYMENT_METHOD_OTHER = 'other'
    
    PAYMENT_METHOD_CHOICES = [
        (PAYMENT_METHOD_CASH, '现金'),
        (PAYMENT_METHOD_BANK_TRANSFER, '银行转账'),
        (PAYMENT_METHOD_ALIPAY, '支付宝'),
        (PAYMENT_METHOD_WECHAT, '微信支付'),
        (PAYMENT_METHOD_CREDIT_CARD, '信用卡'),
        (PAYMENT_METHOD_OTHER, '其他'),
    ]
    
    PAYMENT_STATUS_PENDING = 'pending'
    PAYMENT_STATUS_COMPLETED = 'completed'
    PAYMENT_STATUS_FAILED = 'failed'
    PAYMENT_STATUS_REFUNDED = 'refunded'
    PAYMENT_STATUS_PARTIAL_REFUND = 'partial_refund'
    
    PAYMENT_STATUS_CHOICES = [
        (PAYMENT_STATUS_PENDING, '待处理'),
        (PAYMENT_STATUS_COMPLETED, '已完成'),
        (PAYMENT_STATUS_FAILED, '失败'),
        (PAYMENT_STATUS_REFUNDED, '已退款'),
        (PAYMENT_STATUS_PARTIAL_REFUND, '部分退款'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='payments', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='payments', verbose_name=_('客户'), blank=True, null=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, related_name='payments', verbose_name=_('发票'), blank=True, null=True)
    
    payment_number = models.CharField(_('支付编号'), max_length=50, unique=True, blank=True, null=True)
    transaction_id = models.CharField(_('交易流水号'), max_length=100, blank=True, null=True)
    
    payment_method = models.CharField(_('支付方式'), max_length=30, choices=PAYMENT_METHOD_CHOICES, default=PAYMENT_METHOD_BANK_TRANSFER)
    status = models.CharField(_('状态'), max_length=20, choices=PAYMENT_STATUS_CHOICES, default=PAYMENT_STATUS_PENDING)
    
    amount = models.DecimalField(_('支付金额'), max_digits=15, decimal_places=2, default=0)
    currency = models.CharField(_('货币'), max_length=10, default='CNY')
    refund_amount = models.DecimalField(_('退款金额'), max_digits=15, decimal_places=2, default=0)
    
    payment_date = models.DateTimeField(_('支付时间'), blank=True, null=True)
    
    bank_name = models.CharField(_('银行名称'), max_length=100, blank=True, null=True)
    bank_account = models.CharField(_('银行账号'), max_length=50, blank=True, null=True)
    bank_account_name = models.CharField(_('账户名称'), max_length=100, blank=True, null=True)
    
    notes = models.TextField(_('备注'), blank=True, null=True)
    receipt_url = models.URLField(_('收据URL'), blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_payments',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('支付记录')
        verbose_name_plural = _('支付记录')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.payment_number or f"Payment-{self.id}"
    
    def get_tenant(self):
        return self.tenant
    
    def save(self, *args, **kwargs):
        if not self.payment_number:
            from datetime import datetime
            today = datetime.now()
            count = Payment.objects.filter(
                created_at__year=today.year,
                created_at__month=today.month
            ).count() + 1
            self.payment_number = f"PAY{today.strftime('%Y%m%d')}{count:05d}"
        
        if self.status == self.PAYMENT_STATUS_COMPLETED and not self.payment_date:
            self.payment_date = timezone.now()
        
        super().save(*args, **kwargs)
        
        if self.invoice and self.status == self.PAYMENT_STATUS_COMPLETED:
            self.invoice.paid_amount += self.amount
            self.invoice.calculate_amounts()
            self.invoice.save()
