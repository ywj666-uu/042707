from django.db import models
from django.utils.translation import gettext_lazy as _
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from datetime import date, timedelta
from apps.customers.models import Customer
from apps.spaces.models import Space
from apps.bookings.models import Booking


class UserPreference(models.Model):
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='user_preferences', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='preferences', verbose_name=_('客户'))
    
    preferred_space_types = models.JSONField(_('偏好空间类型'), default=list, blank=True)
    preferred_sites = models.JSONField(_('偏好站点'), default=list, blank=True)
    preferred_amenities = models.JSONField(_('偏好设施'), default=list, blank=True)
    
    preferred_hourly_rate_min = models.DecimalField(_('偏好小时单价下限'), max_digits=10, decimal_places=2, blank=True, null=True)
    preferred_hourly_rate_max = models.DecimalField(_('偏好小时单价上限'), max_digits=10, decimal_places=2, blank=True, null=True)
    preferred_daily_rate_min = models.DecimalField(_('偏好日单价下限'), max_digits=10, decimal_places=2, blank=True, null=True)
    preferred_daily_rate_max = models.DecimalField(_('偏好日单价上限'), max_digits=10, decimal_places=2, blank=True, null=True)
    preferred_monthly_rate_min = models.DecimalField(_('偏好月单价下限'), max_digits=10, decimal_places=2, blank=True, null=True)
    preferred_monthly_rate_max = models.DecimalField(_('偏好月单价上限'), max_digits=10, decimal_places=2, blank=True, null=True)
    
    preferred_capacity_min = models.IntegerField(_('偏好最小容量'), blank=True, null=True)
    preferred_capacity_max = models.IntegerField(_('偏好最大容量'), blank=True, null=True)
    preferred_floors = models.JSONField(_('偏好楼层'), default=list, blank=True)
    
    preferred_booking_days = models.JSONField(_('偏好预订日'), default=list, blank=True)
    preferred_booking_times = models.JSONField(_('偏好预订时段'), default=list, blank=True)
    
    booking_frequency = models.DecimalField(_('预订频率(次/月)'), max_digits=10, decimal_places=2, default=0)
    avg_booking_duration_hours = models.DecimalField(_('平均预订时长(小时)'), max_digits=10, decimal_places=2, default=0)
    avg_booking_advance_days = models.DecimalField(_('平均提前预订天数'), max_digits=10, decimal_places=2, default=0)
    
    space_type_scores = models.JSONField(_('空间类型评分'), default=dict, blank=True)
    site_scores = models.JSONField(_('站点评分'), default=dict, blank=True)
    amenity_scores = models.JSONField(_('设施评分'), default=dict, blank=True)
    
    explicit_preferences = models.BooleanField(_('是否显式设置'), default=False)
    last_updated = models.DateTimeField(_('最后更新时间'), auto_now=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('用户偏好')
        verbose_name_plural = _('用户偏好')
        unique_together = ['customer', 'tenant']
    
    def __str__(self):
        return f"{self.customer.name} - 偏好设置"
    
    def get_tenant(self):
        return self.tenant


class SpaceRating(models.Model):
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='space_ratings', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='space_ratings', verbose_name=_('客户'))
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='ratings', verbose_name=_('空间'))
    booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, related_name='ratings', verbose_name=_('预订'), blank=True, null=True)
    
    rating = models.IntegerField(_('评分'), validators=[MinValueValidator(1), MaxValueValidator(5)])
    cleanliness_rating = models.IntegerField(_('清洁度评分'), validators=[MinValueValidator(1), MaxValueValidator(5)], blank=True, null=True)
    comfort_rating = models.IntegerField(_('舒适度评分'), validators=[MinValueValidator(1), MaxValueValidator(5)], blank=True, null=True)
    service_rating = models.IntegerField(_('服务评分'), validators=[MinValueValidator(1), MaxValueValidator(5)], blank=True, null=True)
    value_rating = models.IntegerField(_('性价比评分'), validators=[MinValueValidator(1), MaxValueValidator(5)], blank=True, null=True)
    
    comment = models.TextField(_('评价'), blank=True, null=True)
    tags = models.JSONField(_('标签'), default=list, blank=True)
    images = models.JSONField(_('图片'), default=list, blank=True)
    
    is_anonymous = models.BooleanField(_('匿名评价'), default=False)
    is_verified = models.BooleanField(_('已验证'), default=True)
    is_helpful = models.BooleanField(_('有帮助'), default=False)
    helpful_count = models.IntegerField(_('有帮助计数'), default=0)
    
    reply = models.TextField(_('回复'), blank=True, null=True)
    reply_at = models.DateTimeField(_('回复时间'), blank=True, null=True)
    
    rated_at = models.DateTimeField(_('评价时间'), auto_now_add=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('空间评分')
        verbose_name_plural = _('空间评分')
        ordering = ['-rated_at']
        unique_together = ['customer', 'booking']
    
    def __str__(self):
        return f"{self.customer.name} - {self.space.name} - {self.rating}星"
    
    def get_tenant(self):
        return self.tenant


class Recommendation(models.Model):
    RECOMMENDATION_TYPE_COLLABORATIVE = 'collaborative'
    RECOMMENDATION_TYPE_CONTENT_BASED = 'content_based'
    RECOMMENDATION_TYPE_HYBRID = 'hybrid'
    RECOMMENDATION_TYPE_POPULARITY = 'popularity'
    RECOMMENDATION_TYPE_NEW = 'new'
    
    RECOMMENDATION_TYPE_CHOICES = [
        (RECOMMENDATION_TYPE_COLLABORATIVE, '协同过滤'),
        (RECOMMENDATION_TYPE_CONTENT_BASED, '内容过滤'),
        (RECOMMENDATION_TYPE_HYBRID, '混合推荐'),
        (RECOMMENDATION_TYPE_POPULARITY, '热门推荐'),
        (RECOMMENDATION_TYPE_NEW, '新品推荐'),
    ]
    
    RECOMMENDATION_SCENARIO_HOME = 'home'
    RECOMMENDATION_SCENARIO_POST_BOOKING = 'post_booking'
    RECOMMENDATION_SCENARIO_SEARCH = 'search'
    RECOMMENDATION_SCENARIO_PERSONAL = 'personal'
    
    RECOMMENDATION_SCENARIO_CHOICES = [
        (RECOMMENDATION_SCENARIO_HOME, '首页推荐'),
        (RECOMMENDATION_SCENARIO_POST_BOOKING, '预订后推荐'),
        (RECOMMENDATION_SCENARIO_SEARCH, '搜索推荐'),
        (RECOMMENDATION_SCENARIO_PERSONAL, '个人推荐'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='recommendations', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='recommendations', verbose_name=_('客户'), blank=True, null=True)
    
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='recommendations', verbose_name=_('空间'))
    
    recommendation_type = models.CharField(_('推荐类型'), max_length=30, choices=RECOMMENDATION_TYPE_CHOICES)
    scenario = models.CharField(_('推荐场景'), max_length=30, choices=RECOMMENDATION_SCENARIO_CHOICES, default=RECOMMENDATION_SCENARIO_HOME)
    
    score = models.DecimalField(_('推荐分数'), max_digits=10, decimal_places=4, default=0)
    rank = models.IntegerField(_('排名'), default=0)
    
    reason = models.TextField(_('推荐原因'), blank=True, null=True)
    factors = models.JSONField(_('影响因素'), default=dict, blank=True)
    
    was_clicked = models.BooleanField(_('是否点击'), default=False)
    was_booked = models.BooleanField(_('是否预订'), default=False)
    click_count = models.IntegerField(_('点击次数'), default=0)
    
    recommendation_date = models.DateField(_('推荐日期'))
    expires_at = models.DateTimeField(_('过期时间'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('推荐记录')
        verbose_name_plural = _('推荐记录')
        ordering = ['-recommendation_date', '-score']
        indexes = [
            models.Index(fields=['customer', 'recommendation_date', 'score']),
            models.Index(fields=['space', 'was_booked']),
        ]
    
    def __str__(self):
        return f"{self.space.name} - {self.score}分"
    
    def get_tenant(self):
        return self.tenant


class UserSimilarity(models.Model):
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='user_similarities', verbose_name=_('租户'))
    customer1 = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='similarities_as_customer1', verbose_name=_('客户1'))
    customer2 = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='similarities_as_customer2', verbose_name=_('客户2'))
    
    similarity_score = models.DecimalField(_('相似度分数'), max_digits=8, decimal_places=4, default=0)
    cosine_similarity = models.DecimalField(_('余弦相似度'), max_digits=8, decimal_places=4, default=0)
    pearson_correlation = models.DecimalField(_('皮尔逊相关系数'), max_digits=8, decimal_places=4, blank=True, null=True)
    jaccard_similarity = models.DecimalField(_('Jaccard相似度'), max_digits=8, decimal_places=4, blank=True, null=True)
    
    common_spaces = models.JSONField(_('共同预订空间'), default=list, blank=True)
    common_space_types = models.JSONField(_('共同偏好空间类型'), default=list, blank=True)
    common_amenities = models.JSONField(_('共同偏好设施'), default=list, blank=True)
    
    calculated_at = models.DateTimeField(_('计算时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('用户相似度')
        verbose_name_plural = _('用户相似度')
        unique_together = ['customer1', 'customer2', 'tenant']
        ordering = ['-similarity_score']
    
    def __str__(self):
        return f"{self.customer1.name} <-> {self.customer2.name}: {self.similarity_score}"
    
    def get_tenant(self):
        return self.tenant


class SpaceSimilarity(models.Model):
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='space_similarities', verbose_name=_('租户'))
    space1 = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='similarities_as_space1', verbose_name=_('空间1'))
    space2 = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='similarities_as_space2', verbose_name=_('空间2'))
    
    similarity_score = models.DecimalField(_('相似度分数'), max_digits=8, decimal_places=4, default=0)
    content_similarity = models.DecimalField(_('内容相似度'), max_digits=8, decimal_places=4, default=0)
    collaborative_similarity = models.DecimalField(_('协同相似度'), max_digits=8, decimal_places=4, blank=True, null=True)
    
    space_type_match = models.BooleanField(_('空间类型匹配'), default=False)
    site_match = models.BooleanField(_('站点匹配'), default=False)
    price_similarity = models.DecimalField(_('价格相似度'), max_digits=8, decimal_places=4, default=0)
    amenity_overlap = models.DecimalField(_('设施重叠度'), max_digits=8, decimal_places=4, default=0)
    capacity_similarity = models.DecimalField(_('容量相似度'), max_digits=8, decimal_places=4, default=0)
    
    common_booking_customers = models.JSONField(_('共同预订客户'), default=list, blank=True)
    
    calculated_at = models.DateTimeField(_('计算时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('空间相似度')
        verbose_name_plural = _('空间相似度')
        unique_together = ['space1', 'space2', 'tenant']
        ordering = ['-similarity_score']
    
    def __str__(self):
        return f"{self.space1.name} <-> {self.space2.name}: {self.similarity_score}"
    
    def get_tenant(self):
        return self.tenant


class RecommendationFeedback(models.Model):
    FEEDBACK_TYPE_CLICK = 'click'
    FEEDBACK_TYPE_BOOK = 'book'
    FEEDBACK_TYPE_LIKE = 'like'
    FEEDBACK_TYPE_DISLIKE = 'dislike'
    FEEDBACK_TYPE_SKIP = 'skip'
    
    FEEDBACK_TYPE_CHOICES = [
        (FEEDBACK_TYPE_CLICK, '点击'),
        (FEEDBACK_TYPE_BOOK, '预订'),
        (FEEDBACK_TYPE_LIKE, '喜欢'),
        (FEEDBACK_TYPE_DISLIKE, '不喜欢'),
        (FEEDBACK_TYPE_SKIP, '跳过'),
    ]
    
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='recommendation_feedbacks', verbose_name=_('租户'))
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='recommendation_feedbacks', verbose_name=_('客户'))
    space = models.ForeignKey(Space, on_delete=models.CASCADE, related_name='recommendation_feedbacks', verbose_name=_('空间'))
    recommendation = models.ForeignKey(Recommendation, on_delete=models.SET_NULL, related_name='feedbacks', verbose_name=_('推荐记录'), blank=True, null=True)
    
    feedback_type = models.CharField(_('反馈类型'), max_length=20, choices=FEEDBACK_TYPE_CHOICES)
    feedback_value = models.DecimalField(_('反馈值'), max_digits=5, decimal_places=2, default=0)
    
    comment = models.TextField(_('评论'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    
    class Meta:
        verbose_name = _('推荐反馈')
        verbose_name_plural = _('推荐反馈')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.customer.name} - {self.space.name} - {self.get_feedback_type_display()}"
    
    def get_tenant(self):
        return self.tenant
