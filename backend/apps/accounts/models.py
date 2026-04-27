from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils.translation import gettext_lazy as _


class Permission(models.Model):
    MODULE_CHOICES = [
        ('accounts', '用户管理'),
        ('tenants', '租户管理'),
        ('spaces', '空间管理'),
        ('bookings', '预订管理'),
        ('customers', '客户管理'),
        ('billing', '计费管理'),
        ('recommendations', '推荐系统'),
        ('reports', '报表分析'),
        ('system', '系统设置'),
    ]
    
    ACTION_CHOICES = [
        ('view', '查看'),
        ('create', '创建'),
        ('edit', '编辑'),
        ('delete', '删除'),
        ('approve', '审批'),
        ('export', '导出'),
    ]
    
    name = models.CharField(_('权限名称'), max_length=100)
    code = models.CharField(_('权限代码'), max_length=100, unique=True)
    module = models.CharField(_('模块'), max_length=50, choices=MODULE_CHOICES)
    action = models.CharField(_('操作'), max_length=20, choices=ACTION_CHOICES)
    description = models.TextField(_('描述'), blank=True, null=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('权限')
        verbose_name_plural = _('权限')
        ordering = ['module', 'action']
    
    def __str__(self):
        return f"{self.name} ({self.code})"
    
    def save(self, *args, **kwargs):
        if not self.code:
            self.code = f"{self.module}_{self.action}"
        super().save(*args, **kwargs)


class Role(models.Model):
    name = models.CharField(_('角色名称'), max_length=100)
    code = models.CharField(_('角色代码'), max_length=100)
    description = models.TextField(_('描述'), blank=True, null=True)
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='roles', verbose_name=_('租户'), blank=True, null=True)
    is_system = models.BooleanField(_('系统角色'), default=False)
    permissions = models.ManyToManyField(Permission, related_name='roles', verbose_name=_('权限'), blank=True)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('角色')
        verbose_name_plural = _('角色')
        unique_together = ['code', 'tenant']
        ordering = ['-created_at']
    
    def __str__(self):
        if self.tenant:
            return f"{self.name} ({self.tenant.name})"
        return self.name


class User(AbstractUser):
    phone = models.CharField(_('手机号'), max_length=20, blank=True, null=True)
    avatar = models.ImageField(_('头像'), upload_to='avatars/', blank=True, null=True)
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.SET_NULL, related_name='users', verbose_name=_('租户'), blank=True, null=True)
    roles = models.ManyToManyField(Role, related_name='users', verbose_name=_('角色'), blank=True)
    is_tenant_admin = models.BooleanField(_('租户管理员'), default=False)
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('用户')
        verbose_name_plural = _('用户')
        ordering = ['-date_joined']
    
    def __str__(self):
        if self.first_name and self.last_name:
            return f"{self.first_name}{self.last_name}"
        return self.username
    
    def get_all_permissions(self):
        permissions = set()
        for role in self.roles.all():
            permissions.update(role.permissions.values_list('code', flat=True))
        return permissions
    
    def has_permission(self, permission_code):
        if self.is_superuser:
            return True
        return permission_code in self.get_all_permissions()
