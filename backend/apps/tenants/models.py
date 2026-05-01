from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings


class Tenant(models.Model):
    STATUS_CHOICES = [
        ('active', '活跃'),
        ('inactive', '非活跃'),
        ('suspended', '已暂停'),
        ('trial', '试用'),
    ]
    
    PLAN_CHOICES = [
        ('free', '免费版'),
        ('basic', '基础版'),
        ('professional', '专业版'),
        ('enterprise', '企业版'),
    ]
    
    name = models.CharField(_('租户名称'), max_length=200)
    code = models.CharField(_('租户代码'), max_length=50, unique=True)
    logo = models.ImageField(_('Logo'), upload_to='tenant_logos/', blank=True, null=True)
    description = models.TextField(_('描述'), blank=True, null=True)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default='active')
    plan = models.CharField(_('套餐'), max_length=20, choices=PLAN_CHOICES, default='basic')
    max_users = models.IntegerField(_('最大用户数'), default=10)
    max_spaces = models.IntegerField(_('最大空间数'), default=5)
    max_bookings_per_month = models.IntegerField(_('每月最大预订数'), default=100)
    contact_name = models.CharField(_('联系人姓名'), max_length=100, blank=True, null=True)
    contact_email = models.EmailField(_('联系邮箱'), blank=True, null=True)
    contact_phone = models.CharField(_('联系电话'), max_length=20, blank=True, null=True)
    address = models.TextField(_('地址'), blank=True, null=True)
    city = models.CharField(_('城市'), max_length=100, blank=True, null=True)
    province = models.CharField(_('省份'), max_length=100, blank=True, null=True)
    country = models.CharField(_('国家'), max_length=100, default='中国')
    postal_code = models.CharField(_('邮编'), max_length=20, blank=True, null=True)
    trial_start_date = models.DateField(_('试用开始日期'), blank=True, null=True)
    trial_end_date = models.DateField(_('试用结束日期'), blank=True, null=True)
    subscription_start_date = models.DateField(_('订阅开始日期'), blank=True, null=True)
    subscription_end_date = models.DateField(_('订阅结束日期'), blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, 
        on_delete=models.SET_NULL, 
        related_name='created_tenants', 
        verbose_name=_('创建人'), 
        blank=True, 
        null=True
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('租户')
        verbose_name_plural = _('租户')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def get_active_users_count(self):
        return self.users.filter(is_active=True).count()
    
    def get_active_spaces_count(self):
        return self.spaces.filter(is_active=True).count()


class Site(models.Model):
    STATUS_CHOICES = [
        ('active', '运营中'),
        ('inactive', '非运营'),
        ('construction', '建设中'),
        ('maintenance', '维护中'),
    ]
    
    tenant = models.ForeignKey(Tenant, on_delete=models.CASCADE, related_name='sites', verbose_name=_('租户'))
    name = models.CharField(_('站点名称'), max_length=200)
    code = models.CharField(_('站点代码'), max_length=50)
    description = models.TextField(_('描述'), blank=True, null=True)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default='active')
    address = models.TextField(_('地址'), blank=True, null=True)
    city = models.CharField(_('城市'), max_length=100, blank=True, null=True)
    province = models.CharField(_('省份'), max_length=100, blank=True, null=True)
    country = models.CharField(_('国家'), max_length=100, default='中国')
    postal_code = models.CharField(_('邮编'), max_length=20, blank=True, null=True)
    latitude = models.DecimalField(_('纬度'), max_digits=10, decimal_places=7, blank=True, null=True)
    longitude = models.DecimalField(_('经度'), max_digits=10, decimal_places=7, blank=True, null=True)
    total_floors = models.IntegerField(_('总楼层数'), default=1)
    opening_time = models.TimeField(_('开门时间'), default='08:00:00')
    closing_time = models.TimeField(_('关门时间'), default='22:00:00')
    contact_name = models.CharField(_('联系人姓名'), max_length=100, blank=True, null=True)
    contact_email = models.EmailField(_('联系邮箱'), blank=True, null=True)
    contact_phone = models.CharField(_('联系电话'), max_length=20, blank=True, null=True)
    amenities = models.JSONField(_('设施'), default=list, blank=True)
    images = models.JSONField(_('图片'), default=list, blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('站点')
        verbose_name_plural = _('站点')
        unique_together = ['code', 'tenant']
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.tenant.name})"
    
    def get_active_spaces_count(self):
        return self.spaces.filter(is_active=True).count()
    
    def get_total_capacity(self):
        from apps.spaces.models import Space
        return sum(space.capacity for space in self.spaces.filter(is_active=True, space_type=Space.SPACE_TYPE_DESK))


class TenantConfig(models.Model):
    tenant = models.OneToOneField(Tenant, on_delete=models.CASCADE, related_name='config', verbose_name=_('租户'))
    default_currency = models.CharField(_('默认货币'), max_length=10, default='CNY')
    default_timezone = models.CharField(_('默认时区'), max_length=50, default='Asia/Shanghai')
    booking_advance_days = models.IntegerField(_('预订提前天数'), default=30)
    booking_min_duration_hours = models.DecimalField(_('最短预订时长(小时)'), max_digits=5, decimal_places=2, default=1.0)
    booking_max_duration_hours = models.DecimalField(_('最长预订时长(小时)'), max_digits=5, decimal_places=2, default=24.0)
    cancellation_hours_before = models.IntegerField(_('取消预订提前小时数'), default=24)
    enable_auto_reminder = models.BooleanField(_('启用自动提醒'), default=True)
    reminder_hours_before = models.IntegerField(_('提醒提前小时数'), default=2)
    enable_water_electricity_billing = models.BooleanField(_('启用水电计费'), default=True)
    water_unit_price = models.DecimalField(_('水单价'), max_digits=10, decimal_places=2, default=5.00)
    electricity_unit_price = models.DecimalField(_('电单价'), max_digits=10, decimal_places=2, default=1.50)
    tax_rate = models.DecimalField(_('税率'), max_digits=5, decimal_places=2, default=0.00)
    invoice_prefix = models.CharField(_('发票前缀'), max_length=20, default='INV')
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('租户配置')
        verbose_name_plural = _('租户配置')
    
    def __str__(self):
        return f"{self.tenant.name} 配置"
