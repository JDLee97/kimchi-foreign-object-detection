"""
집계 실행 접수·재처리·끊긴 실행 정리 (04 API-23~26). 집계 본체는 aggregate.py (워커가 실행)
"""
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError
from redis.exceptions import RedisError

from .models import PipelineRun, RunStatus


@dataclass
class PipelineError(Exception):
    http: int
    error_code: str
    message: str


def fail_stale_runs():
    """30분 넘게 RUNNING인 실행 → FAILED(INTERRUPTED). 실행·조회 API가 먼저 호출"""
    now = timezone.now()
    limit = now - timedelta(seconds=settings.PIPELINE_STALE_SECONDS)
    with transaction.atomic():
        for run in PipelineRun.objects.select_for_update().filter(status=RunStatus.RUNNING, started_at__lt=limit):
            for stage in run.checkpoint.values():
                if stage.get('status') == 'RUNNING':
                    stage.update(status='FAILED', error='실행이 중단됨')
            run.status, run.error_code, run.ended_at = RunStatus.FAILED, 'INTERRUPTED', now
            run.save(update_fields=['status', 'error_code', 'ended_at', 'checkpoint'])


# ------------------------------------------------------------ API-23 집계 실행
def start_run(date_from, date_to):
    now = timezone.now()
    return _create_and_queue(
        scope={'date_from': date_from.isoformat(), 'date_to': date_to.isoformat(), 'source_mode': 'LIVE'},
        cutoff_at=now - timedelta(seconds=settings.PIPELINE_CUTOFF_DELAY_SECONDS), started_at=now)


# ------------------------------------------------------------ API-26 재처리
def retry_run(origin):
    """원래 실행은 그대로 두고 같은 기간·기준 시각으로 새 실행을 만듦"""
    if origin.status != RunStatus.FAILED:
        raise PipelineError(409, 'RUN_NOT_FAILED', '실패한 집계만 재처리할 수 있습니다')
    return _create_and_queue(scope=origin.scope, cutoff_at=origin.cutoff_at, started_at=timezone.now(),
                             retry_of_run=origin)


def _create_and_queue(**values):
    from .tasks import run_pipeline
    try:
        with transaction.atomic():                         # DB 제약: RUNNING 1개
            run = PipelineRun.objects.create(**values)
    except IntegrityError:
        raise PipelineError(409, 'RUN_IN_PROGRESS', '실행 중인 집계가 있습니다')
    try:
        run_pipeline.delay(run.pk)                         # 저장(commit)한 뒤 등록
    except (BrokerError, RedisError) as e:
        PipelineRun.objects.filter(pk=run.pk).update(
            status=RunStatus.FAILED, error_code='QUEUE_UNAVAILABLE', ended_at=timezone.now())
        raise PipelineError(503, 'QUEUE_UNAVAILABLE', '작업 대기열에 연결할 수 없습니다') from e
    return run
