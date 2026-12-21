"""
[비동기] Celery 앱
- 브로커(작업 대기열) = Redis (settings.CELERY_BROKER_URL)
- 각 앱의 tasks.py를 자동으로 찾음 → inspections/tasks.py
워커 실행 (backend 폴더에서): celery -A config worker -l info
"""
import os

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

app = Celery('config')
app.config_from_object('django.conf:settings', namespace='CELERY')   # settings의 CELERY_* 값 사용
app.autodiscover_tasks()


# [12-5] Worker 측정값(L04·L09·L10·L11)을 9101 포트로 내보냄 → Prometheus job 'worker'
# - 작업은 자식 프로세스들이 하므로 PROMETHEUS_MULTIPROC_DIR 폴더에 모아 합산 (compose.override.yaml)
# - 환경변수가 없으면(가상환경 실행 등) 아무것도 안 함
@worker_ready.connect
def expose_worker_metrics(**kwargs):
    if not os.getenv('PROMETHEUS_MULTIPROC_DIR'):
        return
    from prometheus_client import CollectorRegistry, multiprocess, start_http_server

    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    start_http_server(9101, addr='0.0.0.0', registry=registry)
