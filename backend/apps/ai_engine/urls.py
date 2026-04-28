from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views

router = DefaultRouter()
router.register(r'scenarios', views.DecisionScenarioViewSet, basename='decision-scenario')
router.register(r'bayesian-networks', views.BayesianNetworkViewSet, basename='bayesian-network')
router.register(r'rl-agents', views.RLAgentViewSet, basename='rl-agent')
router.register(r'decision-records', views.DecisionRecordViewSet, basename='decision-record')
router.register(r'training-logs', views.TrainingLogViewSet, basename='training-log')

urlpatterns = [
    path('', include(router.urls)),
    
    path('predict/churn/', views.predict_churn, name='predict-churn'),
    path('recommend/pricing/', views.recommend_pricing, name='recommend-pricing'),
    path('recommend/retention/', views.recommend_retention_actions, name='recommend-retention'),
    
    path('train/rl/', views.train_rl_agents, name='train-rl'),
    
    path('status/', views.engine_status, name='engine-status'),
    path('statistics/', views.decision_statistics, name='decision-statistics'),
    
    path('config/', views.get_configuration, name='get-config'),
    path('config/update/', views.update_configuration, name='update-config'),
]
