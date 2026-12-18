"""
[비동기] Celery 앱
- 브로커(작업 대기열) = Redis (settings.CELERY_BROKER_URL)
- 각 앱의 tasks.py를 자동으로 찾음 → inspections/tasks.py
워커 실행 (backend 폴더에서): celery -A config worker -l info
"""
import os

from celery import Celery

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('config')
app.config_from_object('django.conf:settings', namespace='CELERY')   # settings의 CELERY_* 값 사용
app.autodiscover_tasks()
