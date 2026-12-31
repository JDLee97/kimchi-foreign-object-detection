"""
[12-5] Prometheus 측정 지표 (03. 실험시나리오 '측정 지표' 탭 L01~L11)
- Django(접수)와 Worker(완료·시간)가 같이 쓰는 정의 파일
- Django는 /metrics (metrics_view), Worker는 9101 포트(config/celery.py)로 숫자를 내보냄
- Worker는 프로세스가 여러 개라서 PROMETHEUS_MULTIPROC_DIR(compose.override.yaml)로 값을 합침
"""
from django.http import HttpResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

INSPECT_PATH = '/api/inspections/'

# L01 검사 접수 건수 (202 비동기 접수, 201 동기 완료, 200 같은 요청 재전송)
HTTP_COUNT = Counter(
    'kimchi_http_requests_total', '검사 접수 요청 수',
    ['route', 'method', 'status'])

# L09·L11 작업 완료 건수 (success / failure, 실패는 error_code도 남김)
FINISHED = Counter(
    'kimchi_worker_jobs_finished_total', '끝난 검사 작업 수',
    ['outcome', 'error_code'])

# 구간별 시간 (초)
#   queue_wait  L04 작업 대기시간   = 워커 시작 시각 - Job 생성 시각
#   ai_http     L05 AI 요청~응답    = Worker → FastAPI 왕복
#   db_save     L08 DB 저장시간     = save_result() 앞뒤
#   end_to_end  L10 전체 완료시간   = 결과 저장 시각 - Job 생성 시각
STAGE = Histogram(
    'kimchi_stage_duration_seconds', '파이프라인 구간별 시간',
    ['stage'],
    buckets=(.005, .01, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60, 120, 300, 600))

# 실시간 검사 (API-19). 사진 검사 지표와 섞이지 않게 따로 셈
LIVE_FRAMES = Counter(
    'kimchi_live_frames_total', '실시간 프레임 접수 수 (accepted / queue_failed)',
    ['result'])
LIVE_FINISHED = Counter(
    'kimchi_live_frames_finished_total', '추론이 끝난 실시간 프레임 수',
    ['outcome', 'error_code'])
#   queue_wait, ai_http, db_save는 사진 검사와 같은 구간. end_to_end = 접수 ~ 결과 저장
LIVE_STAGE = Histogram(
    'kimchi_live_stage_duration_seconds', '실시간 프레임 구간별 시간',
    ['stage'],
    buckets=(.005, .01, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60, 120, 300, 600))


class HttpMetricsMiddleware:
    """L01: POST /api/inspections/ 응답이 202·201·200이면 접수 +1 (views.py는 그대로)"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (request.path_info == INSPECT_PATH and request.method == 'POST'
                and response.status_code in (200, 201, 202)):
            HTTP_COUNT.labels(INSPECT_PATH, 'POST', str(response.status_code)).inc()
        return response


def metrics_view(request):
    """GET /metrics : Prometheus가 5초마다 가져감"""
    HTTP_COUNT.labels(INSPECT_PATH, 'POST', '202')     # 요청 전에도 0으로 보이게
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
