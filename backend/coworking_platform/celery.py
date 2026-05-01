import os
from celery import Celery
from django.conf import settings

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'coworking_platform.settings')

app = Celery('coworking_platform')

app.config_from_object('django.conf:settings', namespace='CELERY')

app.autodiscover_tasks()

app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='Asia/Shanghai',
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=False,
    task_store_errors_even_if_ignored=True,
    beat_schedule={
        'update-utilization-models-daily': {
            'task': 'apps.ai_engine.tasks.update_utilization_models',
            'schedule': 86400.0,
        },
        'generate-daily-reports': {
            'task': 'apps.ai_engine.tasks.generate_daily_reports',
            'schedule': 86400.0,
        },
        'retrain-pricing-models-weekly': {
            'task': 'apps.ai_engine.tasks.retrain_pricing_models',
            'schedule': 604800.0,
        },
        'check-model-degradation-hourly': {
            'task': 'apps.ai_engine.tasks.check_model_degradation',
            'schedule': 3600.0,
        },
    },
)

@app.task(bind=True)
def debug_task(self):
    print(f'Request: {self.request!r}')
    return {'status': 'success', 'task_id': self.request.id}
