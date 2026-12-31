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

from inspections.serializers import UTCDateTimeField

from .models import MartDaily, MartDefectDaily, PipelineRun, RunStatus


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
        cutoff_at=_new_cutoff(now), started_at=now)


# ------------------------------------------------------------ API-26 재처리
def retry_run(origin):
    """원래 실행은 그대로 두고 같은 기간으로 새 실행을 만듦. 기준 시각도 이어받지만, 그보다 늦은 기준 시각으로
    성공한 실행이 이미 있으면 게시된 숫자가 옛 시각으로 되돌아가지 않게 새 기준 시각을 씀 (Bronze부터)"""
    if origin.status != RunStatus.FAILED:
        raise PipelineError(409, 'RUN_NOT_FAILED', '실패한 집계만 재처리할 수 있습니다')
    now = timezone.now()
    newer = PipelineRun.objects.filter(status=RunStatus.SUCCESS, cutoff_at__gt=origin.cutoff_at).exists()
    return _create_and_queue(scope=origin.scope, cutoff_at=_new_cutoff(now) if newer else origin.cutoff_at,
                             started_at=now, retry_of_run=origin)


def _new_cutoff(now):
    return now - timedelta(seconds=settings.PIPELINE_CUTOFF_DELAY_SECONDS)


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


# ------------------------------------------------------------ API-22 현황 조회
def daily_dashboard(day):
    """게시된 마트만 읽음. 마트에 없는 날짜의 숫자는 0이 아니라 None (화면 '확인 불가')"""
    days = [day - timedelta(days=n) for n in range(6, -1, -1)]
    marts = {m.inspected_date: m for m in
             MartDaily.objects.filter(inspected_date__range=(days[0], day)).select_related('run')}
    mart = marts.get(day)
    # 검사가 0건인 날은 마트에 행이 없음 → 그 날짜를 집계한 최근 성공 실행의 기준 시각을 씀
    run = mart.run if mart else PipelineRun.objects.filter(
        status=RunStatus.SUCCESS, scope__date_from__lte=day.isoformat(),
        scope__date_to__gte=day.isoformat()).order_by('-ended_at').first()
    cutoff_at = run.cutoff_at if run else None
    defects = MartDefectDaily.objects.filter(inspected_date=day).order_by('-box_count', 'class_label')
    return {
        'date': day.isoformat(),
        'cutoff_at': UTCDateTimeField().to_representation(cutoff_at),
        'is_latest': cutoff_at is not None and timezone.localdate(cutoff_at) > day,
        'total': mart.ok_count + mart.ng_count + mart.unknown_count if mart else None,
        'ok': mart.ok_count if mart else None,
        'ng': mart.ng_count if mart else None,
        'unknown': mart.unknown_count if mart else None,
        'failed': None,                                    # 실시간은 실패를 저장하지 않음
        'ng_rate': _ng_rate(mart),
        'ng_rate_7d': [{'date': d.isoformat(), 'ng_rate': _ng_rate(marts.get(d))} for d in days],
        'defects': list(defects.values('class_label', 'box_count')),
    }


def _ng_rate(mart):
    judged = mart.ok_count + mart.ng_count if mart else 0
    return round(mart.ng_count / judged * 100, 1) if judged else None
