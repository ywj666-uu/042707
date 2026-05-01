from django.db import models
from django.utils.translation import gettext_lazy as _
import json


class DecisionScenario(models.Model):
    SCENARIO_RENEWAL = 'renewal'
    SCENARIO_PRICING = 'pricing'
    SCENARIO_RECOMMENDATION = 'recommendation'
    SCENARIO_CUSTOMER_RETENTION = 'retention'
    SCENARIO_SPACE_ALLOCATION = 'allocation'
    SCENARIO_CUSTOM = 'custom'
    
    SCENARIO_CHOICES = [
        (SCENARIO_RENEWAL, '客户续约决策'),
        (SCENARIO_PRICING, '定价策略决策'),
        (SCENARIO_RECOMMENDATION, '推荐策略决策'),
        (SCENARIO_CUSTOMER_RETENTION, '客户挽留决策'),
        (SCENARIO_SPACE_ALLOCATION, '空间分配决策'),
        (SCENARIO_CUSTOM, '自定义场景'),
    ]
    
    ENGINE_BAYESIAN = 'bayesian'
    ENGINE_RL = 'reinforcement_learning'
    ENGINE_HYBRID = 'hybrid'
    ENGINE_RULE = 'rule_based'
    
    ENGINE_CHOICES = [
        (ENGINE_BAYESIAN, '贝叶斯网络'),
        (ENGINE_RL, '强化学习'),
        (ENGINE_HYBRID, '混合引擎'),
        (ENGINE_RULE, '规则引擎'),
    ]
    
    name = models.CharField(_('场景名称'), max_length=200)
    code = models.CharField(_('场景代码'), max_length=100, unique=True)
    scenario_type = models.CharField(_('场景类型'), max_length=50, choices=SCENARIO_CHOICES, default=SCENARIO_CUSTOM)
    engine_type = models.CharField(_('决策引擎'), max_length=50, choices=ENGINE_CHOICES, default=ENGINE_HYBRID)
    
    description = models.TextField(_('描述'), blank=True, null=True)
    is_active = models.BooleanField(_('是否启用'), default=True)
    
    config = models.JSONField(_('配置参数'), default=dict, blank=True)
    feature_schema = models.JSONField(_('特征定义'), default=dict, blank=True)
    action_schema = models.JSONField(_('动作定义'), default=dict, blank=True)
    reward_schema = models.JSONField(_('奖励定义'), default=dict, blank=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('决策场景')
        verbose_name_plural = _('决策场景')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_scenario_type_display()})"


class BayesianNetwork(models.Model):
    STATUS_DRAFT = 'draft'
    STATUS_TRAINED = 'trained'
    STATUS_DEPLOYED = 'deployed'
    
    STATUS_CHOICES = [
        (STATUS_DRAFT, '草稿'),
        (STATUS_TRAINED, '已训练'),
        (STATUS_DEPLOYED, '已部署'),
    ]
    
    name = models.CharField(_('网络名称'), max_length=200)
    code = models.CharField(_('网络代码'), max_length=100, unique=True)
    scenario = models.ForeignKey(DecisionScenario, on_delete=models.CASCADE, related_name='bayesian_networks', verbose_name=_('关联场景'))
    
    nodes_definition = models.JSONField(_('节点定义'), default=list, blank=True)
    edges_definition = models.JSONField(_('边定义'), default=list, blank=True)
    cpds_definition = models.JSONField(_('条件概率表'), default=dict, blank=True)
    
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_DRAFT)
    model_path = models.CharField(_('模型路径'), max_length=500, blank=True, null=True)
    
    training_data_size = models.IntegerField(_('训练数据量'), default=0)
    last_trained_at = models.DateTimeField(_('最后训练时间'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('贝叶斯网络')
        verbose_name_plural = _('贝叶斯网络')
        ordering = ['-created_at']
    
    def __str__(self):
        return self.name


class RLAgent(models.Model):
    ALGORITHM_DQN = 'dqn'
    ALGORITHM_PPO = 'ppo'
    ALGORITHM_A2C = 'a2c'
    ALGORITHM_SAC = 'sac'
    ALGORITHM_TD3 = 'td3'
    
    ALGORITHM_CHOICES = [
        (ALGORITHM_DQN, 'DQN (深度Q网络)'),
        (ALGORITHM_PPO, 'PPO (近端策略优化)'),
        (ALGORITHM_A2C, 'A2C (优势演员评论家)'),
        (ALGORITHM_SAC, 'SAC (软动作评判)'),
        (ALGORITHM_TD3, 'TD3 (双延迟深度确定性策略梯度)'),
    ]
    
    STATUS_IDLE = 'idle'
    STATUS_TRAINING = 'training'
    STATUS_EVALUATING = 'evaluating'
    STATUS_DEPLOYED = 'deployed'
    
    STATUS_CHOICES = [
        (STATUS_IDLE, '空闲'),
        (STATUS_TRAINING, '训练中'),
        (STATUS_EVALUATING, '评估中'),
        (STATUS_DEPLOYED, '已部署'),
    ]
    
    name = models.CharField(_('Agent名称'), max_length=200)
    code = models.CharField(_('Agent代码'), max_length=100, unique=True)
    scenario = models.ForeignKey(DecisionScenario, on_delete=models.CASCADE, related_name='rl_agents', verbose_name=_('关联场景'))
    
    algorithm = models.CharField(_('算法'), max_length=20, choices=ALGORITHM_CHOICES, default=ALGORITHM_PPO)
    config = models.JSONField(_('算法配置'), default=dict, blank=True)
    
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_IDLE)
    model_path = models.CharField(_('模型路径'), max_length=500, blank=True, null=True)
    
    total_episodes = models.IntegerField(_('总训练回合数'), default=0)
    total_timesteps = models.IntegerField(_('总时间步数'), default=0)
    best_reward = models.FloatField(_('最佳奖励'), default=0.0)
    last_training_at = models.DateTimeField(_('最后训练时间'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('创建时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('强化学习Agent')
        verbose_name_plural = _('强化学习Agent')
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.name} ({self.get_algorithm_display()})"


class DecisionRecord(models.Model):
    OUTCOME_ACCEPTED = 'accepted'
    OUTCOME_REJECTED = 'rejected'
    OUTCOME_PARTIAL = 'partial'
    OUTCOME_PENDING = 'pending'
    
    OUTCOME_CHOICES = [
        (OUTCOME_ACCEPTED, '完全采纳'),
        (OUTCOME_REJECTED, '完全拒绝'),
        (OUTCOME_PARTIAL, '部分采纳'),
        (OUTCOME_PENDING, '待确认'),
    ]
    
    scenario = models.ForeignKey(DecisionScenario, on_delete=models.CASCADE, related_name='decision_records', verbose_name=_('决策场景'))
    engine_type = models.CharField(_('使用引擎'), max_length=50, choices=DecisionScenario.ENGINE_CHOICES)
    
    input_features = models.JSONField(_('输入特征'), default=dict, blank=True)
    decision_output = models.JSONField(_('决策输出'), default=dict, blank=True)
    confidence = models.FloatField(_('置信度'), default=0.0)
    explanation = models.TextField(_('决策解释'), blank=True, null=True)
    
    alternative_decisions = models.JSONField(_('备选决策'), default=list, blank=True)
    risk_assessment = models.JSONField(_('风险评估'), default=dict, blank=True)
    
    outcome = models.CharField(_('执行结果'), max_length=20, choices=OUTCOME_CHOICES, default=OUTCOME_PENDING)
    actual_reward = models.FloatField(_('实际奖励'), default=0.0, blank=True, null=True)
    feedback = models.TextField(_('用户反馈'), blank=True, null=True)
    
    reference_id = models.CharField(_('关联业务ID'), max_length=100, blank=True, null=True)
    reference_type = models.CharField(_('关联业务类型'), max_length=100, blank=True, null=True)
    
    made_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, related_name='decisions_made', verbose_name=_('决策者'), blank=True, null=True)
    tenant = models.ForeignKey('tenants.Tenant', on_delete=models.CASCADE, related_name='decision_records', verbose_name=_('租户'), blank=True, null=True)
    
    created_at = models.DateTimeField(_('决策时间'), auto_now_add=True)
    updated_at = models.DateTimeField(_('更新时间'), auto_now=True)
    
    class Meta:
        verbose_name = _('决策记录')
        verbose_name_plural = _('决策记录')
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['reference_id', 'reference_type']),
            models.Index(fields=['scenario', 'created_at']),
        ]
    
    def __str__(self):
        return f"{self.scenario.name} - {self.created_at.strftime('%Y-%m-%d %H:%M')}"


class TrainingLog(models.Model):
    LOG_TYPE_BAYESIAN = 'bayesian'
    LOG_TYPE_RL = 'reinforcement_learning'
    LOG_TYPE_HYBRID = 'hybrid'
    
    LOG_TYPE_CHOICES = [
        (LOG_TYPE_BAYESIAN, '贝叶斯训练'),
        (LOG_TYPE_RL, '强化学习训练'),
        (LOG_TYPE_HYBRID, '混合训练'),
    ]
    
    STATUS_RUNNING = 'running'
    STATUS_COMPLETED = 'completed'
    STATUS_FAILED = 'failed'
    STATUS_INTERRUPTED = 'interrupted'
    
    STATUS_CHOICES = [
        (STATUS_RUNNING, '运行中'),
        (STATUS_COMPLETED, '已完成'),
        (STATUS_FAILED, '失败'),
        (STATUS_INTERRUPTED, '已中断'),
    ]
    
    log_type = models.CharField(_('训练类型'), max_length=30, choices=LOG_TYPE_CHOICES)
    scenario = models.ForeignKey(DecisionScenario, on_delete=models.CASCADE, related_name='training_logs', verbose_name=_('关联场景'), blank=True, null=True)
    bayesian_network = models.ForeignKey(BayesianNetwork, on_delete=models.SET_NULL, related_name='training_logs', verbose_name=_('贝叶斯网络'), blank=True, null=True)
    rl_agent = models.ForeignKey(RLAgent, on_delete=models.SET_NULL, related_name='training_logs', verbose_name=_('RL Agent'), blank=True, null=True)
    
    status = models.CharField(_('状态'), max_length=20, choices=STATUS_CHOICES, default=STATUS_RUNNING)
    progress = models.FloatField(_('进度'), default=0.0)
    metrics = models.JSONField(_('训练指标'), default=dict, blank=True)
    
    epochs = models.IntegerField(_('训练轮次'), default=0)
    current_epoch = models.IntegerField(_('当前轮次'), default=0)
    
    error_message = models.TextField(_('错误信息'), blank=True, null=True)
    
    started_at = models.DateTimeField(_('开始时间'), auto_now_add=True)
    completed_at = models.DateTimeField(_('完成时间'), blank=True, null=True)
    
    class Meta:
        verbose_name = _('训练日志')
        verbose_name_plural = _('训练日志')
        ordering = ['-started_at']
    
    def __str__(self):
        return f"{self.get_log_type_display()} - {self.get_status_display()}"
