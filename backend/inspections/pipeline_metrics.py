"""
[12-5] L03 Redis 큐 길이 — GET /pipeline-metrics
- Redis 'celery' 리스트에 쌓인(워커가 아직 안 가져간) 작업 수
- 요청 때마다 새로 조회하므로 Gauge를 매번 새 registry에 만듦
"""
from django.conf import settings
from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from redis import Redis


def pipeline_metrics(request):
    registry = CollectorRegistry()
    depth = Gauge('kimchi_redis_queue_depth', 'Redis에서 기다리는 작업 수', registry=registry)
    try:
        with Redis.from_url(settings.CELERY_BROKER_URL,
                            socket_connect_timeout=2, socket_timeout=2) as client:
            queue_name = getattr(settings, 'CELERY_TASK_DEFAULT_QUEUE', 'celery')
            depth.set(client.llen(queue_name))
    except Exception:
        return HttpResponse('Redis queue query failed', status=503)   # Prometheus에서 DOWN으로 보임
    return HttpResponse(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)
