from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from datetime import date
from dateutil.relativedelta import relativedelta


class Customer(models.Model):
    CUSTOMER_TYPE_ENTERPRISE = 'enterprise'
    CUSTOMER_TYPE_STARTUP = 'startup'
    CUSTOMER_TYPE_FREELANCER = 'freelancer'
    CUSTOMER_TYPE_GOVERNMENT = 'government'
    CUSTOMER_TYPE_OTHER = 'other'
    
    CUSTOMER_TYPE_CHOICES = [
        (CUSTOMER_TYPE_ENTERPRISE, '企业客户'),
        (CUSTOMER_TYPE_STARTUP, '初创企业'),
        (CUSTOMER_TYPE_FREELANCER, '自由职业者'),
        (CUSTOMER_TYPE_GOVERNMENT, '政府机构'),
        (CUSTOMER_TYPE_OTHER, '其他'),
    ]
    
    STATUS_ACTIVE = 'active'
    STATUS_INACTIVE = 'inactive'
    STATUS_PROSPECT = 'prospect'
    STATUS_CHURNED = 'churned'
    
    STATUS_CHOICES = [
        (STATUS_ACTIVE, '活跃'),
        (STATUS_INACTIVE, '非活跃'),
        (STATUS_PROSPECT, '潜在客户'),
        (STATUS_CHURNED, '已流失'),
    ]
    
    INDUSTRY_CHOICES = [
        ('tech', '科技'),
        ('finance', '金融'),
        ('education', '教育'),
        ('healthcare', '医疗健康'),
        ('retail', '零售'),
        ('manufacturing', '制造业'),
        ('media', '媒体娱乐'),
        ('consulting', '咨询服务'),
        ('legal', '法律'),
        ('real_estate', '房地产'),
        ('other', '其他'),
    ]
    
    SIZE_CHOICES = [
        ('1-10', '1-10人'),
        ('11-50', '11-50人'),
        ('51-200', '51-200人'),
        ('201-500', '201-500人'),
        ('501-1000', '501-1000人'),
        ('1000+', '1000人以上'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='customers', verbose_name=_('租户'))
    name = models.CharField(_('客户名称'), max_length=200)
    code = models.CharField(_('客户代码'), max_length=50, blank=True, null=True)
    customer_type = models.CharField(_('客户类型'), max_length=20, choices=CUSTOMER_TYPE_CHOICES, default=CUSTOMER_TYPE_ENTERPRISE)
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_PROSPECT)
    
    industry = models.CharField(_('行业'), max_length=50, choices=INDUSTRY_CHOICES, blank=True, null=True)
    company_size = models.CharField(_('公司规模'), max_length=20, choices=SIZE_CHOICES, blank=True, null=True)
    founded_year = models.IntegerField(_('成立年份'), blank=True, null=True)
    annual_revenue = models.DecimalField(_('年营收(万元)'), max_digits=15, decimal_places=2, blank=True, null=True)
    
    contact_name = models.CharField(_('联系人姓名'), max_length=100, blank=True, null=True)
    contact_position = models.CharField(_('联系人职位'), max_length=100, blank=True, null=True)
    contact_phone = models.CharField(_('联系电话'), max_length=20, blank=True, null=True)
    contact_email = models.EmailField(_('联系邮箱'), blank=True, null=True)
    contact_wechat = models.CharField(_('微信号'), max_length=100, blank=True, null=True)
    
    registered_address = models.TextField(_('注册地址'), blank=True, null=True)
    business_license = models.CharField(_('营业执照号'), max_length=50, blank=True, null=True)
    tax_id = models.CharField(_('税号'), max_length=50, blank=True, null=True)
    
    first_contact_date = models.DateField(_('首次接触日期'), blank=True, null=True)
    first_booking_date = models.DateField(_('首次预订日期'), blank=True, null=True)
    latest_booking_date = models.DateField(_('最近预订日期'), blank=True, null=True)
    
    total_bookings = models.IntegerField(_('总预订次数'), default=0)
    total_spent = models.DecimalField(_('累计消费'), max_digits=15, decimal_places=2, default=0)
    avg_monthly_spent = models.DecimalField(_('平均月消费'), max_digits=12, decimal_places=2, default=0)
    
    contract_start_date = models.DateField(_('合同开始日期'), blank=True, null=True)
    contract_end_date = models.DateField(_('合同结束日期'), blank=True, null=True)
    auto_renewal = models.BooleanField(_('自动续约'), default=False)
    
    tags = models.JSONField(_('标签'), default=list, blank=True)
    notes = models.TextField(_('备注'), blank=True, null=True)
    rating = models.IntegerField(_('客户评级'), validators=[MinValueValidator(1), MaxValueValidator(5)], blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_customers',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='assigned_customers',
        verbose_name=_('负责人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('客户')
        verbose_name_plural = _('客户')
        unique_together = ['code', 'tenant']
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name
    
    def get_tenant(self):
        return self.tenant
    
    def get_contract_days_remaining(self):
        if self.contract_end_date:
            today = date.today()
            delta = self.contract_end_date - today
            return max(0, delta.days)
        return None
    
    def get_contract_months_remaining(self):
        days = self.get_contract_days_remaining()
        if days is not None:
            return days // 30
        return None
    
    def get_customer_lifetime_months(self):
        if self.first_booking_date:
            today = date.today()
            delta = relativedelta(today, self.first_booking_date)
            return delta.years * 12 + delta.months
        return 0
    
    def get_avg_spent_per_booking(self):
        if self.total_bookings > 0:
            return self.total_spent / self.total_bookings
        return 0


class CustomerProfile(models.Model):
    SEGMENT_VIP = 'vip'
    SEGMENT_REGULAR = 'regular'
    SEGMENT_NEW = 'new'
    SEGMENT_AT_RISK = 'at_risk'
    SEGMENT_LOYAL = 'loyal'
    
    SEGMENT_CHOICES = [
        (SEGMENT_VIP, 'VIP客户'),
        (SEGMENT_REGULAR, '普通客户'),
        (SEGMENT_NEW, '新客户'),
        (SEGMENT_AT_RISK, '风险客户'),
        (SEGMENT_LOYAL, '忠诚客户'),
    ]
    
    PREFERRED_TIMING_MORNING = 'morning'
    PREFERRED_TIMING_AFTERNOON = 'afternoon'
    PREFERRED_TIMING_EVENING = 'evening'
    PREFERRED_TIMING_WEEKEND = 'weekend'
    
    PREFERRED_TIMING_CHOICES = [
        (PREFERRED_TIMING_MORNING, '上午(9:00-12:00)'),
        (PREFERRED_TIMING_AFTERNOON, '下午(13:00-18:00)'),
        (PREFERRED_TIMING_EVENING, '晚上(18:00-22:00)'),
        (PREFERRED_TIMING_WEEKEND, '周末'),
    ]
    
    customer = models.OneToOneField(Customer, on_delete=models.CASCADE, related_name='profile', verbose_name=_('客户'))
    
    segment = models.CharField(_('客户细分'), max_length=20, choices=SEGMENT_CHOICES, default=SEGMENT_NEW)
    rfm_score = models.IntegerField(_('RFM分数'), default=0, validators=[MinValueValidator(0), MaxValueValidator(10)])
    loyalty_score = models.DecimalField(_('忠诚度分数'), max_digits=5, decimal_places=2, default=0)
    
    preferred_space_types = models.JSONField(_('偏好空间类型'), default=list, blank=True)
    preferred_sites = models.JSONField(_('偏好站点'), default=list, blank=True)
    preferred_timings = models.JSONField(_('偏好时段'), default=list, blank=True)
    
    avg_booking_duration_hours = models.DecimalField(_('平均预订时长(小时)'), max_digits=10, decimal_places=2, default=0)
    avg_booking_advance_days = models.DecimalField(_('平均提前预订天数'), max_digits=10, decimal_places=2, default=0)
    booking_frequency_per_month = models.DecimalField(_('月均预订次数'), max_digits=10, decimal_places=2, default=0)
    
    cancellation_rate = models.DecimalField(_('取消率(%)'), max_digits=5, decimal_places=2, default=0)
    no_show_rate = models.DecimalField(_('未出现率(%)'), max_digits=5, decimal_places=2, default=0)
    
    last_interaction_date = models.DateField(_('最近互动日期'), blank=True, null=True)
    interaction_count_30d = models.IntegerField(_('30天互动次数'), default=0)
    
    needs_amenities = models.JSONField(_('需求设施'), default=list, blank=True)
    budget_range_min = models.DecimalField(_('预算下限'), max_digits=10, decimal_places=2, blank=True, null=True)
    budget_range_max = models.DecimalField(_('预算上限'), max_digits=10, decimal_places=2, blank=True, null=True)
    
    churn_risk_score = models.DecimalField(_('流失风险分数'), max_digits=5, decimal_places=2, default=0)
    churn_probability = models.DecimalField(_('流失概率(%)'), max_digits=5, decimal_places=2, default=0)
    
    upsell_potential_score = models.DecimalField(_('增购潜力分数'), max_digits=5, decimal_places=2, default=0)
    cross_sell_potential_score = models.DecimalField(_('交叉销售潜力分数'), max_digits=5, decimal_places=2, default=0)
    
    behavioral_features = models.JSONField(_('行为特征'), default=dict, blank=True)
    engagement_features = models.JSONField(_('参与度特征'), default=dict, blank=True)
    
    profile_updated_at = models.DateTimeField(_('画像更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('客户画像')
        verbose_name_plural = _('客户画像')
    
    def __str__(self):
        return f"{self.customer.name} - 客户画像"
    
    def calculate_rfm_score(self):
        today = date.today()
        
        recency = 10
        if self.customer.latest_booking_date:
            days_since_last = (today - self.customer.latest_booking_date).days
            if days_since_last <= 7:
                recency = 10
            elif days_since_last <= 14:
                recency = 8
            elif days_since_last <= 30:
                recency = 6
            elif days_since_last <= 90:
                recency = 4
            else:
                recency = 2
        
        frequency = min(10, self.customer.total_bookings) if self.customer.total_bookings > 0 else 0
        
        monetary = 0
        if self.customer.avg_monthly_spent > 0:
            if self.customer.avg_monthly_spent >= 10000:
                monetary = 10
            elif self.customer.avg_monthly_spent >= 5000:
                monetary = 8
            elif self.customer.avg_monthly_spent >= 2000:
                monetary = 6
            elif self.customer.avg_monthly_spent >= 1000:
                monetary = 4
            else:
                monetary = 2
        
        self.rfm_score = (recency + frequency + monetary) // 3
        
        if self.rfm_score >= 8:
            self.segment = self.SEGMENT_VIP
        elif self.rfm_score >= 6:
            self.segment = self.SEGMENT_LOYAL
        elif self.rfm_score >= 4:
            self.segment = self.SEGMENT_REGULAR
        elif self.rfm_score >= 2:
            self.segment = self.SEGMENT_NEW
        else:
            self.segment = self.SEGMENT_AT_RISK
        
        return self.rfm_score


class ChurnPrediction(models.Model):
    RISK_LEVEL_LOW = 'low'
    RISK_LEVEL_MEDIUM = 'medium'
    RISK_LEVEL_HIGH = 'high'
    RISK_LEVEL_CRITICAL = 'critical'
    
    RISK_LEVEL_CHOICES = [
        (RISK_LEVEL_LOW, '低风险'),
        (RISK_LEVEL_MEDIUM, '中等风险'),
        (RISK_LEVEL_HIGH, '高风险'),
        (RISK_LEVEL_CRITICAL, '极高风险'),
    ]
    
    PREDICTION_STATUS_PENDING = 'pending'
    PREDICTION_STATUS_CONFIRMED = 'confirmed'
    PREDICTION_STATUS_FALSE_POSITIVE = 'false_positive'
    PREDICTION_STATUS_RETAINED = 'retained'
    
    PREDICTION_STATUS_CHOICES = [
        (PREDICTION_STATUS_PENDING, '待确认'),
        (PREDICTION_STATUS_CONFIRMED, '已确认流失'),
        (PREDICTION_STATUS_FALSE_POSITIVE, '误判'),
        (PREDICTION_STATUS_RETAINED, '已挽留'),
    ]
    
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='churn_predictions', verbose_name=_('客户'))
    
    prediction_date = models.DateField(_('预测日期'))
    churn_probability = models.DecimalField(_('流失概率(%)'), max_digits=5, decimal_places=2, validators=[MinValueValidator(0), MaxValueValidator(100)])
    risk_level = models.CharField(_('风险等级'), max_length=20, choices=RISK_LEVEL_CHOICES, default=RISK_LEVEL_LOW)
    
    contract_end_days = models.IntegerField(_('合同剩余天数'), blank=True, null=True)
    days_since_last_booking = models.IntegerField(_('距上次预订天数'), blank=True, null=True)
    booking_trend_30d = models.DecimalField(_('30天预订趋势'), max_digits=10, decimal_places=2, default=0)
    spending_trend_30d = models.DecimalField(_('30天消费趋势'), max_digits=10, decimal_places=2, default=0)
    
    engagement_score = models.DecimalField(_('参与度分数'), max_digits=5, decimal_places=2, default=0)
    satisfaction_score = models.DecimalField(_('满意度分数'), max_digits=5, decimal_places=2, default=0)
    
    top_risk_factors = models.JSONField(_('主要风险因素'), default=list, blank=True)
    recommended_actions = models.JSONField(_('建议措施'), default=list, blank=True)
    
    model_version = models.CharField(_('模型版本'), max_length=50, blank=True, null=True)
    confidence_score = models.DecimalField(_('置信度'), max_digits=5, decimal_places=2, blank=True, null=True)
    
    prediction_status = models.CharField(_('预测状态'), max_length=20, choices=PREDICTION_STATUS_CHOICES, default=PREDICTION_STATUS_PENDING)
    action_taken = models.TextField(_('采取的措施'), blank=True, null=True)
    action_taken_date = models.DateField(_('措施采取日期'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('流失预测')
        verbose_name_plural = _('流失预测')
        ordering = ['-prediction_date', '-churn_probability']
    
    def __str__(self):
        return f"{self.customer.name} - {self.prediction_date} - {self.churn_probability}%"
    
    def determine_risk_level(self):
        if self.churn_probability >= 80:
            self.risk_level = self.RISK_LEVEL_CRITICAL
        elif self.churn_probability >= 60:
            self.risk_level = self.RISK_LEVEL_HIGH
        elif self.churn_probability >= 30:
            self.risk_level = self.RISK_LEVEL_MEDIUM
        else:
            self.risk_level = self.RISK_LEVEL_LOW
        return self.risk_level
    
    def save(self, *args, **kwargs):
        self.determine_risk_level()
        super().save(*args, **kwargs)


class CustomerInteraction(models.Model):
    INTERACTION_TYPE_CALL = 'call'
    INTERACTION_TYPE_EMAIL = 'email'
    INTERACTION_TYPE_MEETING = 'meeting'
    INTERACTION_TYPE_VISIT = 'visit'
    INTERACTION_TYPE_OTHER = 'other'
    
    INTERACTION_TYPE_CHOICES = [
        (INTERACTION_TYPE_CALL, '电话'),
        (INTERACTION_TYPE_EMAIL, '邮件'),
        (INTERACTION_TYPE_MEETING, '会议'),
        (INTERACTION_TYPE_VISIT, '拜访'),
        (INTERACTION_TYPE_OTHER, '其他'),
    ]
    
    OUTCOME_POSITIVE = 'positive'
    OUTCOME_NEUTRAL = 'neutral'
    OUTCOME_NEGATIVE = 'negative'
    
    OUTCOME_CHOICES = [
        (OUTCOME_POSITIVE, '积极'),
        (OUTCOME_NEUTRAL, '中性'),
        (OUTCOME_NEGATIVE, '消极'),
    ]
    
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='interactions', verbose_name=_('客户'))
    interaction_type = models.CharField(_('互动类型'), max_length=20, choices=INTERACTION_TYPE_CHOICES)
    title = models.CharField(_('标题'), max_length=200)
    description = models.TextField(_('描述'), blank=True, null=True)
    
    interaction_date = models.DateTimeField(_('互动时间'))
    duration_minutes = models.IntegerField(_('持续时间(分钟)'), blank=True, null=True)
    
    outcome = models.CharField(_('结果'), max_length=20, choices=OUTCOME_CHOICES, default=OUTCOME_NEUTRAL)
    follow_up_needed = models.BooleanField(_('需要跟进'), default=False)
    follow_up_date = models.DateField(_('跟进日期'), blank=True, null=True)
    
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name='created_interactions',
        verbose_name=_('创建人'),
        blank=True,
        null=True
    )
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('客户互动')
        verbose_name_plural = _('客户互动')
        ordering = ['-interaction_date']
    
    def __str__(self):
        return f"{self.title} - {self.customer.name}"
