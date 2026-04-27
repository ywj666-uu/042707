from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from apps.tenants.models import Site


class Space(models.Model):
    SPACE_TYPE_DESK = 'desk'
    SPACE_TYPE_MEETING_ROOM = 'meeting_room'
    SPACE_TYPE_PRIVATE_OFFICE = 'private_office'
    SPACE_TYPE_EVENT_SPACE = 'event_space'
    SPACE_TYPE_PHONE_BOOTH = 'phone_booth'
    SPACE_TYPE_LOUNGE = 'lounge'
    
    SPACE_TYPE_CHOICES = [
        (SPACE_TYPE_DESK, '工位'),
        (SPACE_TYPE_MEETING_ROOM, '会议室'),
        (SPACE_TYPE_PRIVATE_OFFICE, '独立办公室'),
        (SPACE_TYPE_EVENT_SPACE, '活动空间'),
        (SPACE_TYPE_PHONE_BOOTH, '电话亭'),
        (SPACE_TYPE_LOUNGE, '休闲区'),
    ]
    
    STATUS_AVAILABLE = 'available'
    STATUS_MAINTENANCE = 'maintenance'
    STATUS_OCCUPIED = 'occupied'
    STATUS_RESERVED = 'reserved'
    
    STATUS_CHOICES = [
        (STATUS_AVAILABLE, '可用'),
        (STATUS_MAINTENANCE, '维护中'),
        (STATUS_OCCUPIED, '已占用'),
        (STATUS_RESERVED, '已预留'),
    ]
    
    BOOKING_TYPE_HOURLY = 'hourly'
    BOOKING_TYPE_DAILY = 'daily'
    BOOKING_TYPE_MONTHLY = 'monthly'
    BOOKING_TYPE_FLEXIBLE = 'flexible'
    
    BOOKING_TYPE_CHOICES = [
        (BOOKING_TYPE_HOURLY, '按小时'),
        (BOOKING_TYPE_DAILY, '按天'),
        (BOOKING_TYPE_MONTHLY, '按月'),
        (BOOKING_TYPE_FLEXIBLE, '灵活'),
    ]
    
    site = models.ForeignKey(Site, on_delete=models.CASCADE, related_name='spaces', verbose_name=_('站点'))
    name = models.CharField(_('空间名称'), max_length=200)
    code = models.CharField(_('空间代码'), max_length=50)
    space_type = models.CharField(_('空间类型'), max_length=50, choices=SPACE_TYPE_CHOICES)
    description = models.TextField(_('描述'), blank=True, null=True)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_AVAILABLE)
    is_active = models.BooleanField(_('是否启用'), default=True)
    
    floor = models.IntegerField(_('楼层'), default=1)
    area = models.DecimalField(_('面积(平方米)'), max_digits=10, decimal_places=2, blank=True, null=True)
    capacity = models.IntegerField(_('容纳人数'), default=1)
    
    booking_type = models.CharField(_('预订类型'), max_length=20, choices=BOOKING_TYPE_CHOICES, default=BOOKING_TYPE_FLEXIBLE)
    hourly_rate = models.DecimalField(_('小时单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    daily_rate = models.DecimalField(_('日单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    monthly_rate = models.DecimalField(_('月单价'), max_digits=10, decimal_places=2, blank=True, null=True)
    
    min_booking_hours = models.DecimalField(_('最短预订时长(小时)'), max_digits=5, decimal_places=2, default=1.0)
    max_booking_hours = models.DecimalField(_('最长预订时长(小时)'), max_digits=5, decimal_places=2, default=24.0)
    advance_booking_days = models.IntegerField(_('提前预订天数'), default=30)
    cancellation_hours = models.IntegerField(_('取消提前小时数'), default=24)
    
    amenities = models.JSONField(_('设施'), default=list, blank=True)
    images = models.JSONField(_('图片'), default=list, blank=True)
    layout_image = models.ImageField(_('布局图'), upload_to='space_layouts/', blank=True, null=True)
    
    tags = models.JSONField(_('标签'), default=list, blank=True)
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_spaces',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('空间')
        verbose_name_plural = _('空间')
        unique_together = ['code', 'site']
        ordering = ['site', 'floor', 'code']
    
    def __str__(self):
        return f"{self.name} ({self.get_space_type_display()})"
    
    def get_tenant(self):
        return self.site.tenant
    
    def is_available_at(self, start_time, end_time, exclude_booking_id=None):
        from apps.bookings.models import Booking
        
        conflicting_bookings = Booking.objects.filter(
            space=self,
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
            start_time__lt=end_time,
            end_time__gt=start_time
        )
        
        if exclude_booking_id:
            conflicting_bookings = conflicting_bookings.exclude(id=exclude_booking_id)
        
        return not conflicting_bookings.exists()
    
    def get_availability_for_date(self, target_date):
        from apps.bookings.models import Booking
        from datetime import datetime, time
        
        bookings = Booking.objects.filter(
            space=self,
            status__in=[Booking.STATUS_CONFIRMED, Booking.STATUS_CHECKED_IN],
            start_time__date=target_date
        ).order_by('start_time')
        
        booked_slots = []
        for booking in bookings:
            booked_slots.append({
                'start': booking.start_time,
                'end': booking.end_time,
                'booking_id': booking.id,
                'customer_name': booking.customer.name if booking.customer else None
            })
        
        return {
            'space_id': self.id,
            'space_name': self.name,
            'date': target_date,
            'booked_slots': booked_slots,
            'is_fully_available': len(booked_slots) == 0
        }


class SpaceType(models.Model):
    name = models.CharField(_('类型名称'), max_length=100)
    code = models.CharField(_('类型代码'), max_length=50, unique=True)
    description = models.TextField(_('描述'), blank=True, null=True)
    icon = models.CharField(_('图标'), max_length=100, blank=True, null=True)
    color = models.CharField(_('颜色'), max_length=20, blank=True, null=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('空间类型')
        verbose_name_plural = _('空间类型')
        ordering = ['sort_order', 'name']
    
    def __str__(self):
        return self.name


class Amenity(models.Model):
    name = models.CharField(_('设施名称'), max_length=100)
    code = models.CharField(_('设施代码'), max_length=50, unique=True)
    icon = models.CharField(_('图标'), max_length=100, blank=True, null=True)
    description = models.TextField(_('描述'), blank=True, null=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    sort_order = models.IntegerField(_('排序'), default=0)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('设施')
        verbose_name_plural = _('设施')
        ordering = ['sort_order', 'name']
    
    def __str__(self):
        return self.name


class SpaceMaintenance(models.Model):
    STATUS_SCHEDULED = 'scheduled'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_COMPLETED = 'completed'
    STATUS_CANCELLED = 'cancelled'
    
    STATUS_CHOICES = [
        (STATUS_SCHEDULED, '已计划'),
        (STATUS_IN_PROGRESS, '进行中'),
        (STATUS_COMPLETED, '已完成'),
        (STATUS_CANCELLED, '已取消'),
    ]
    
    MAINTENANCE_TYPE_REGULAR = 'regular'
    MAINTENANCE_TYPE_REPAIR = 'repair'
    MAINTENANCE_TYPE_INSPECTION = 'inspection'
    MAINTENANCE_TYPE_OTHER = 'other'
    
    MAINTENANCE_TYPE_CHOICES = [
        (MAINTENANCE_TYPE_REGULAR, '定期维护'),
        (MAINTENANCE_TYPE_REPAIR, '维修'),
        (MAINTENANCE_TYPE_INSPECTION, '检查'),
        (MAINTENANCE_TYPE_OTHER, '其他'),
    ]
    
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='maintenances', verbose_name=_('空间'))
    title = models.CharField(_('标题'), max_length=200)
    description = models.TextField(_('描述'), blank=True, null=True)
    maintenance_type = models.CharField(_('维护类型'), max_length=20, choices=MAINTENANCE_TYPE_CHOICES, default=MAINTENANCE_TYPE_REGULAR)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_SCHEDULED)
    
    scheduled_start = models.DateTimeField(_('计划开始时间'))
    scheduled_end = models.DateTimeField(_('计划结束时间'))
    actual_start = models.DateTimeField(_('实际开始时间'), blank=True, null=True)
    actual_end = models.DateTimeField(_('实际结束时间'), blank=True, null=True)
    
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_maintenances',
        verbose_name=_('负责人'),
        blank=True,
        null=True
    )
    
    cost = models.DecimalField(_('费用'), max_digits=10, decimal_places=2, blank=True, null=True)
    notes = models.TextField(_('备注'), blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_maintenances',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('空间维护')
        verbose_name_plural = _('空间维护')
        ordering = ['-scheduled_start']
    
    def __str__(self):
        return f"{self.title} - {self.space.name}"
