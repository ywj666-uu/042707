from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.core.exceptions import ValidationError
from datetime import datetime, timedelta
from apps.spaces.models import Space
from apps.customers.models import Customer


class Booking(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_PENDING = 'pending'
    STATUS_CONFIRMED = 'confirmed'
    STATUS_CHECKED_IN = 'checked_in'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    STATUS_NO_SHOW = 'no_show'
    
    STATUS_CHOICES = [
        (STATUS_DRAFT, '草稿'),
        (STATUS_PENDING, '待确认'),
        (STATUS_CONFIRMED, '已确认'),
        (STATUS_CHECKED_IN, '已签到'),
        (STATUS_COMPLETED, '已完成'),
        (STATUS_CANCELLED, '已取消'),
        (STATUS_NO_SHOW, '未出现'),
    ]
    
    BOOKING_TYPE_HOURLY = 'hourly'
    BOOKING_TYPE_DAILY = 'daily'
    BOOKING_TYPE_MONTHLY = 'monthly'
    BOOKING_TYPE_LONG_TERM = 'long_term'
    
    BOOKING_TYPE_CHOICES = [
        (BOOKING_TYPE_HOURLY, '按小时'),
        (BOOKING_TYPE_DAILY, '按天'),
        (BOOKING_TYPE_MONTHLY, '按月'),
        (BOOKING_TYPE_LONG_TERM, '长期'),
    ]
    
    PAYMENT_STATUS_PENDING = 'pending'
    PAYMENT_STATUS_PAID = 'paid'
    PAYMENT_STATUS_PARTIAL = 'partial'
    PAYMENT_STATUS_REFUNDED = 'refunded'
    PAYMENT_STATUS_FAILED = 'failed'
    
    PAYMENT_STATUS_CHOICES = [
        (PAYMENT_STATUS_PENDING, '待支付'),
        (PAYMENT_STATUS_PAID, '已支付'),
        (PAYMENT_STATUS_PARTIAL, '部分支付'),
        (PAYMENT_STATUS_REFUNDED, '已退款'),
        (PAYMENT_STATUS_FAILED, '支付失败'),
    ]
    
    booking_number = models.CharField(_('预订编号'), max_length=50, unique=True, blank=True, null=True)
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='bookings', verbose_name=_('空间'))
    customer = models.ForeignKey(Customer, on_delete=models.SET_NULL, related_name='bookings', verbose_name=_('客户'), blank=True, null=True)
    
    booking_type = models.CharField(_('预订类型'), max_length=20, choices=BOOKING_TYPE_CHOICES, default=BOOKING_TYPE_HOURLY)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    payment_status = models.CharField(_('支付状态'), max_length=20, choices=PAYMENT_STATUS_CHOICES, default=PAYMENT_STATUS_PENDING)
    
    start_time = models.DateTimeField(_('开始时间'))
    end_time = models.DateTimeField(_('结束时间'))
    actual_checkin_time = models.DateTimeField(_('实际签到时间'), blank=True, null=True)
    actual_checkout_time = models.DateTimeField(_('实际签退时间'), blank=True, null=True)
    
    guests_count = models.IntegerField(_('客人数量'), default=1)
    purpose = models.TextField(_('用途'), blank=True, null=True)
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    hourly_rate = models.DecimalField(_('小时单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    daily_rate = models.DecimalField(_('日单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    monthly_rate = models.DecimalField(_('月单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    
    base_amount = models.DecimalField(_('基础金额'), max_digits=12, decimal_places=2, default=0)
    discount_amount = models.DecimalField(_('折扣金额'), max_digits=12, decimal_places=2, default=0)
    tax_amount = models.DecimalField(_('税额'), max_digits=12, decimal_places=2, default=0)
    extra_charges = models.DecimalField(_('额外费用'), max_digits=12, decimal_places=2, default=0)
    total_amount = models.DecimalField(_('总金额'), max_digits=12, decimal_places=2, default=0)
    paid_amount = models.DecimalField(_('已支付金额'), max_digits=12, decimal_places=2, default=0)
    
    discount_code = models.CharField(_('折扣码'), max_length=50, blank=True, null=True)
    invoice_needed = models.BooleanField(_('需要发票'), default=False)
    invoice_info = models.JSONField(_('发票信息'), default=dict, blank=True)
    
    is_recurring = models.BooleanField(_('是否周期性预订'), default=False)
    recurring_rule = models.JSONField(_('周期性规则'), default=dict, blank=True, null=True)
    parent_booking = models.ForeignKey('self', on_delete=models.SET_NULL, related_name='child_bookings', verbose_name=_('父预订'), blank=True, null=True)
    
    cancellation_reason = models.TextField(_('取消原因'), blank=True, null=True)
    cancellation_time = models.DateTimeField(_('取消时间'), blank=True, null=True)
    refund_amount = models.DecimalField(_('退款金额'), max_digits=12, decimal_places=2, blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_bookings',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_bookings',
        verbose_name=_('负责人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('预订')
        verbose_name_plural = _('预订')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['start_time', 'end_time']),
            models.Index(fields=['status', 'payment_status']),
            models.Index(fields=['space', 'start_time']),
        ]
    
    def __str__(self):
        return f"{self.booking_number or self.id} - {self.space.name}"
    
    def clean(self):
        if self.start_time and self.end_time:
            if self.start_time >= self.end_time:
                raise ValidationError('开始时间必须早于结束时间')
        
        if self.pk is None:
            if self.has_conflict():
                raise ValidationError('该时间段已有预订，请选择其他时间')
    
    def save(self, *args, **kwargs):
        if not self.booking_number:
            today = datetime.now()
            count = Booking.objects.filter(
                created_at__year=today.year,
                created_at__month=today.month,
                created_at__day=today.day
            ).count() + 1
            self.booking_number = f"BK{today.strftime('%Y%m%d')}{count:04d}"
        
        if self.space:
            if not self.hourly_rate:
                self.hourly_rate = self.space.hourly_rate
            if not self.daily_rate:
                self.daily_rate = self.space.daily_rate
            if not self.monthly_rate:
                self.monthly_rate = self.space.monthly_rate
        
        self.calculate_total()
        
        super().save(*args, **kwargs)
    
    def calculate_total(self):
        duration_hours = self.get_duration_hours()
        
        if self.booking_type == self.BOOKING_TYPE_HOURLY and self.hourly_rate:
            self.base_amount = duration_hours * self.hourly_rate
        elif self.booking_type == self.BOOKING_TYPE_DAILY and self.daily_rate:
            duration_days = (self.end_time - self.start_time).days + 1
            self.base_amount = duration_days * self.daily_rate
        elif self.booking_type == self.BOOKING_TYPE_MONTHLY and self.monthly_rate:
            self.base_amount = self.monthly_rate
        
        self.total_amount = self.base_amount - self.discount_amount + self.tax_amount + self.extra_charges
    
    def get_duration_hours(self):
        if self.start_time and self.end_time:
            duration = self.end_time - self.start_time
            return duration.total_seconds() / 3600
        return 0
    
    def get_tenant(self):
        return self.space.site.tenant
    
    def has_conflict(self, exclude_self=True):
        conflicting_bookings = Booking.objects.filter(
            space=self.space,
            status__in=[self.STATUS_CONFIRMED, self.STATUS_CHECKED_IN],
            start_time__lt=self.end_time,
            end_time__gt=self.start_time
        )
        
        if exclude_self and self.pk:
            conflicting_bookings = conflicting_bookings.exclude(id=self.pk)
        
        return conflicting_bookings.exists()
    
    def get_conflicting_bookings(self):
        return Booking.objects.filter(
            space=self.space,
            status__in=[self.STATUS_CONFIRMED, self.STATUS_CHECKED_IN],
            start_time__lt=self.end_time,
            end_time__gt=self.start_time
        ).exclude(id=self.pk)
    
    def can_cancel(self):
        if self.status in [self.STATUS_CANCELLED, self.STATUS_COMPLETED, self.STATUS_NO_SHOW]:
            return False
        
        now = datetime.now()
        hours_until_start = (self.start_time - now).total_seconds() / 3600
        
        cancellation_hours = self.space.cancellation_hours if self.space else 24
        return hours_until_start >= cancellation_hours
    
    def get_cancellation_refund_percentage(self):
        if not self.can_cancel():
            return 0
        
        now = datetime.now()
        hours_until_start = (self.start_time - now).total_seconds() / 3600
        
        if hours_until_start >= 48:
            return 100
        elif hours_until_start >= 24:
            return 50
        else:
            return 0


class BookingConflict(models.Model):
    CONFLICT_TYPE_TIME_OVERLAP = 'time_overlap'
    CONFLICT_TYPE_MAINTENANCE = 'maintenance'
    CONFLICT_TYPE_SPACE_UNAVAILABLE = 'space_unavailable'
    CONFLICT_TYPE_CAPACITY_EXCEEDED = 'capacity_exceeded'
    
    CONFLICT_TYPE_CHOICES = [
        (CONFLICT_TYPE_TIME_OVERLAP, '时间重叠'),
        (CONFLICT_TYPE_MAINTENANCE, '维护中'),
        (CONFLICT_TYPE_SPACE_UNAVAILABLE, '空间不可用'),
        (CONFLICT_TYPE_CAPACITY_EXCEEDED, '超出容量'),
    ]
    
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='conflicts', verbose_name=_('预订'))
    conflicting_booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='conflicting_bookings', verbose_name=_('冲突预订'), blank=True, null=True)
    conflict_type = models.CharField(_('冲突类型'), max_length=50, choices=CONFLICT_TYPE_CHOICES)
    description = models.TextField(_('描述'))
    start_time = models.DateTimeField(_('冲突开始时间'))
    end_time = models.DateTimeField(_('冲突结束时间'))
    resolved = models.BooleanField(_('是否已解决'), default=False)
    resolved_at = models.DateTimeField(_('解决时间'), blank=True, null=True)
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='resolved_conflicts',
        verbose_name=_('解决人'),
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('预订冲突')
        verbose_name_plural = _('预订冲突')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.get_conflict_type_display()} - {self.booking.booking_number}"


class BookingHistory(models.Model):
    ACTION_CREATED = 'created'
    ACTION_UPDATED = 'updated'
    ACTION_STATUS_CHANGED = 'status_changed'
    ACTION_PAYMENT_RECEIVED = 'payment_received'
    ACTION_CANCELLED = 'cancelled'
    ACTION_CHECKED_IN = 'checked_in'
    ACTION_CHECKED_OUT = 'checked_out'
    ACTION_REFUNDED = 'refunded'
    
    ACTION_CHOICES = [
        (ACTION_CREATED, '创建'),
        (ACTION_UPDATED, '更新'),
        (ACTION_STATUS_CHANGED, '状态变更'),
        (ACTION_PAYMENT_RECEIVED, '收到付款'),
        (ACTION_CANCELLED, '取消'),
        (ACTION_CHECKED_IN, '签到'),
        (ACTION_CHECKED_OUT, '签退'),
        (ACTION_REFUNDED, '退款'),
    ]
    
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='history', verbose_name=_('预订'))
    action = models.CharField(_('操作'), max_length=50, choices=ACTION_CHOICES)
    description = models.TextField(_('描述'), blank=True, null=True)
    old_status = models.CharField(_('旧状态'), max_length=20, blank=True, null=True)
    new_status = models.CharField(_('新状态'), max_length=20, blank=True, null=True)
    old_payment_status = models.CharField(_('旧支付状态'), max_length=20, blank=True, null=True)
    new_payment_status = models.CharField(_('新支付状态'), max_length=20, blank=True, null=True)
    amount_changed = models.DecimalField(_('金额变更'), max_digits=12, decimal_places=2, blank=True, null=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='booking_history',
        verbose_name=_('操作人'),
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('预订历史')
        verbose_name_plural = _('预订历史')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.get_action_display()} - {self.booking.booking_number}"
