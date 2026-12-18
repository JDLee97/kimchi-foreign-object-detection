"""
[비동기] Celery 워커가 실행하는 작업
- Django(services.submit_inspection·retry_inspection)가 Job(PROCESSING) 저장 후
  run_inspection.delay(job_id)로 Redis에 등록 → 워커가 꺼내서 여기를 실행
- 하는 일은 동기 때와 같음: services._run_and_save (⑤ AI 호출 ~ ⑦ 저장)
"""
import logging
from celery import shared_task

from . import services
from .models import InspectionJob, JobStatus

log = logging.getLogger('inspections')


@shared_task
def run_inspection(job_id):
    job = InspectionJob.objects.select_related('ai_model').filter(pk=job_id).first()
    if job is None or job.status != JobStatus.PROCESSING:     # 이미 끝났거나 INTERRUPTED 처리된 Job
        log.info('작업 건너뜀 job=%s', job_id)
        return
    try:
        services._run_and_save(job, job.ai_model, services.job_image_path(job))
    except services.ServiceError as e:      # AI 실패 → Job은 이미 FAILED로 저장됨 (화면은 조회로 확인)
        log.info('AI 단계 실패 job=%s code=%s', job_id, e.error_code)
