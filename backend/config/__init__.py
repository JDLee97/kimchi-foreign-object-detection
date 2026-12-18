# [비동기] Django가 켜질 때 Celery 앱도 불러옴 → run_inspection.delay() 사용 가능
from .celery import app as celery_app

__all__ = ('celery_app',)
