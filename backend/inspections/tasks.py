"""
[비동기] Celery 워커가 실행하는 작업
- Django(services.submit_inspection·retry_inspection)가 Job(PROCESSING) 저장 후
  run_inspection.delay(job_id)로 Redis에 등록 → 워커가 꺼내서 여기를 실행
- 하는 일은 동기 때와 같음: services._run_and_save (⑤ AI 호출 ~ ⑦ 저장)
"""
import logging
from datetime import datetime

from celery import shared_task
from django.utils import timezone

from . import live_services, services
from .metrics import FINISHED, STAGE
from .models import InspectionJob, JobStatus, LiveSession

log = logging.getLogger('inspections')


def record_finished(job_id, created_at):
    """[12-5] L09·L11 완료 건수 + L10 전체 완료시간 (DB에 저장된 최종 상태 기준)"""
    job = InspectionJob.objects.filter(pk=job_id).only('status', 'error_code', 'finished_at').first()
    if job is None or job.status == JobStatus.PROCESSING:
        return
    if job.status == JobStatus.SUCCESS:
        FINISHED.labels('success', '').inc()
    else:
        FINISHED.labels('failure', job.error_code or 'UNKNOWN').inc()
    end = job.finished_at or timezone.now()
    STAGE.labels('end_to_end').observe(max(0.0, (end - created_at).total_seconds()))


@shared_task
def run_inspection(job_id):
    job = InspectionJob.objects.select_related('ai_model').filter(pk=job_id).first()
    if job is None or job.status != JobStatus.PROCESSING:     # 이미 끝났거나 INTERRUPTED 처리된 Job
        log.info('작업 건너뜀 job=%s', job_id)
        return
    # [12-5] L04 작업 대기시간: Redis에 들어간 뒤 워커가 꺼내기까지
    queue_wait = max(0.0, (timezone.now() - job.created_at).total_seconds())
    STAGE.labels('queue_wait').observe(queue_wait)
    try:
        services._run_and_save(job, job.ai_model, services.job_image_path(job),
                               queue_wait_ms=queue_wait * 1000)
    except services.ServiceError as e:      # AI 실패 → Job은 이미 FAILED로 저장됨 (화면은 조회로 확인)
        log.info('AI 단계 실패 job=%s code=%s', job_id, e.error_code)
    finally:                                # 성공·AI 실패·저장 실패(예외) 모두 집계
        record_finished(job_id, job.created_at)


@shared_task
def run_live_frame(event_id, session_id, captured_at, accepted_at):
    """실시간 프레임 1장 (API-19). 결과는 inference_event(id=event_id)로 저장"""
    session = LiveSession.objects.select_related('ai_model').get(pk=session_id)
    live_services.process_frame(event_id, session, datetime.fromisoformat(captured_at),
                                datetime.fromisoformat(accepted_at))
