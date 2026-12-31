"""
실시간 검사 업무 처리 (04 API-17~21, 03 T05·T07)
- 접수(Django): 프레임을 임시 파일로 저장 → Redis 등록 → 202 + event_id
- 추론(워커)  : AI 호출 → 판정 → inference_event 저장. 판정 규칙은 사진 검사(services.py)와 같음
- AI 오류·시간 초과면 결과를 저장하지 않고 다음 프레임을 처리 (03 DR-03)
- 로그의 job_id 자리에는 event_id를 넣음 (ai-server 로그와 이어 보기, 목록은 log.md)
"""
import time
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError
from redis.exceptions import RedisError

from accounts.models import User

from . import services
from .ai_client import call_ai
from .metrics import LIVE_FINISHED, LIVE_FRAMES, LIVE_STAGE
from .models import (CameraStatus, Decision, DetectionResult, Device, InferenceEvent,
                     LiveSession, SessionStatus, SourceMode)
from .services import ServiceError, log, log_event

TMP_DIR = Path('live') / 'tmp'       # 추론이 끝나면 지우는 프레임 (MEDIA_ROOT 기준)


# ------------------------------------------------------------ API-17 세션 시작
def start_session(user, device):
    """카메라당·작업자당 진행 중 세션 1개 (03 DR-05)"""
    model = services._active_model()
    with transaction.atomic():
        # 같은 작업자의 동시 요청을 한 줄로 세움 (작업자당 1개는 DB 제약이 없음)
        User.objects.select_for_update().get(pk=user.pk)
        running = LiveSession.objects.filter(status=SessionStatus.RUNNING)
        end_stale_sessions(running.filter(user=user) | running.filter(device=device))
        if running.filter(user=user).exists():
            raise ServiceError(409, 'SESSION_RUNNING', '이미 진행 중인 검사가 있습니다')
        try:
            with transaction.atomic():
                session = LiveSession.objects.create(user=user, device=device, ai_model=model)
        except IntegrityError:                          # DB 제약: 카메라별 RUNNING 1개
            raise ServiceError(409, 'SESSION_RUNNING', '다른 작업자가 사용 중인 카메라입니다')
        Device.objects.filter(pk=device.pk).update(last_connected_at=session.started_at)
    return session


def end_stale_sessions(sessions):
    """2분 넘게 결과가 없는 세션 → ENDED. 종료 시각 = 마지막 결과 저장 시각 (없으면 시작 시각)"""
    limit = timezone.now() - timedelta(seconds=settings.LIVE_SESSION_STALE_SECONDS)
    for s in sessions.annotate(last_result=Max('inferenceevent__recorded_at')):
        last = s.last_result or s.started_at
        if last < limit:
            LiveSession.objects.filter(pk=s.pk, status=SessionStatus.RUNNING).update(
                status=SessionStatus.ENDED, ended_at=last)


# ------------------------------------------------------------ API-18 최근 세션
def current_session(user):
    """진행 중인 세션, 없으면 가장 최근 세션"""
    mine = LiveSession.objects.filter(user=user).select_related('ai_model').order_by('-started_at')
    return mine.filter(status=SessionStatus.RUNNING).first() or mine.first()


# ------------------------------------------------------------ API-19 프레임 접수
def submit_frame(session, upload, captured_at, request_start):
    """반환: event_id. 워커가 이 값을 inference_event.id로 저장"""
    if session.status != SessionStatus.RUNNING:
        raise ServiceError(409, 'SESSION_NOT_RUNNING', '종료된 검사입니다')
    t0 = time.perf_counter()
    receive_ms = (timezone.now() - request_start).total_seconds() * 1000
    if services.validate_image(upload) != 'jpg':
        raise ServiceError(400, 'INVALID_IMAGE', 'JPEG 프레임만 보낼 수 있습니다')

    from .tasks import run_live_frame          # tasks.py가 이 파일을 import → 순환 방지
    event_id = str(uuid.uuid4())
    path = frame_path(event_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, 'wb') as f:
            for chunk in upload.chunks():
                f.write(chunk)
        t1 = time.perf_counter()
        log_event('live_frame_accepted', event_id, session_id=session.pk, request_start=request_start,
                  captured_at=captured_at, receive_ms=receive_ms, accept_total_ms=receive_ms + (t1 - t0) * 1000)
        run_live_frame.delay(event_id, session.pk, captured_at.isoformat(), timezone.now().isoformat())
    except (BrokerError, RedisError) as e:
        path.unlink(missing_ok=True)
        LIVE_FRAMES.labels('queue_failed').inc()
        log_event('live_queue_failed', event_id, session_id=session.pk, error_code='QUEUE_UNAVAILABLE',
                  enqueue_ms=(time.perf_counter() - t1) * 1000)
        raise ServiceError(503, 'QUEUE_UNAVAILABLE', '작업 대기열에 연결할 수 없습니다') from e
    except Exception:
        path.unlink(missing_ok=True)
        raise
    LIVE_FRAMES.labels('accepted').inc()
    log_event('live_frame_queued', event_id, session_id=session.pk,
              enqueue_ms=(time.perf_counter() - t1) * 1000)
    return event_id


def frame_path(event_id):
    return Path(settings.MEDIA_ROOT) / TMP_DIR / f'{event_id}.jpg'


# ------------------------------------------------------------ 워커: AI 호출 ~ 저장
def process_frame(event_id, session, captured_at, accepted_at):
    """성공·실패와 관계없이 임시 프레임을 지우고 끝 로그·지표를 남김"""
    path = frame_path(event_id)
    start = timezone.now()
    queue_wait = max(0.0, (start - accepted_at).total_seconds())
    ms = {'queue_wait_ms': queue_wait * 1000, 'ai_http_ms': None, 'inference_ms': None, 'db_save_ms': None}
    LIVE_STAGE.labels('queue_wait').observe(queue_wait)
    log_event('live_frame_started', event_id, session_id=session.pk, start=start,
              queue_wait_ms=ms['queue_wait_ms'])
    decision, error_code = None, 'UNKNOWN'               # 예상 못 한 예외면 UNKNOWN으로 남음
    try:
        decision, error_code = _predict_and_save(event_id, session, captured_at, path, ms)
    finally:
        path.unlink(missing_ok=True)
        end = timezone.now()
        total = max(0.0, (end - accepted_at).total_seconds())
        LIVE_FINISHED.labels('failure' if error_code else 'success', error_code or '').inc()
        LIVE_STAGE.labels('end_to_end').observe(total)
        log_event('live_frame_finished', event_id, session_id=session.pk,
                  status='FAILED' if error_code else 'SUCCESS', error_code=error_code, decision=decision,
                  accepted_at=accepted_at, end=end, **ms, total_ms=total * 1000)


def _predict_and_save(event_id, session, captured_at, path, ms):
    """반환: (판정, 오류 코드). 실패하면 결과를 저장하지 않음"""
    # call_ai·validate_ai_response의 job 자리에 event_id를 넣음 (04 API-13)
    ref = SimpleNamespace(id=event_id, request_id=event_id)
    model = session.ai_model
    t0 = time.perf_counter()
    try:
        resp = call_ai(path, ref, model)
        services.validate_ai_response(resp, ref, model)
    except tuple(services.AI_FAIL_MAP) as e:
        ms['ai_http_ms'] = (time.perf_counter() - t0) * 1000
        return None, services.AI_FAIL_MAP[type(e)][0]
    t1 = time.perf_counter()
    ms.update(ai_http_ms=(t1 - t0) * 1000, inference_ms=resp['inference_ms'])
    LIVE_STAGE.labels('ai_http').observe(t1 - t0)
    try:
        decision = save_live_result(event_id, session, resp, captured_at, path)
    except Exception:
        log.exception('실시간 결과 저장 실패 event=%s session=%s', event_id, session.pk)
        return None, 'SAVE_FAILED'
    db_save = time.perf_counter() - t1
    ms['db_save_ms'] = db_save * 1000
    LIVE_STAGE.labels('db_save').observe(db_save)
    return decision, None


def save_live_result(event_id, session, resp, captured_at, path):
    model = session.ai_model
    decision, reasons, top_label, top_conf = services.decide(resp, model)
    result_ref = save_evidence(event_id, session, path) if decision == Decision.NG else None
    dets = resp['detections']
    try:
        with transaction.atomic():
            event = InferenceEvent.objects.create(
                id=event_id, session=session, source_mode=SourceMode.LIVE, result_ref=result_ref,
                inference_ms=resp['inference_ms'], ai_model=model, model_version=model.model_version,
                rule_version=model.rule_version, predicted_label=top_label, confidence=top_conf,
                ai_decision=decision, reasons=reasons, detection_count=len(dets),
                image_width=resp['image_width'], image_height=resp['image_height'],
                occurred_at=captured_at)
            DetectionResult.objects.bulk_create([
                DetectionResult(event=event, detection_index=i, class_id=d['class_id'],
                                class_label=model.class_map[str(d['class_id'])],
                                confidence=d['confidence'], bbox=d['bbox'])
                for i, d in enumerate(dets)
            ])
    except Exception:
        if result_ref:                                   # 결과가 없으면 증빙도 남기지 않음
            (Path(settings.MEDIA_ROOT) / result_ref).unlink(missing_ok=True)
        raise
    return decision


def save_evidence(event_id, session, path):
    """NG 프레임 보관. 실패해도 판정 결과는 저장 → result_ref = NULL (05 S04-03)"""
    ref = Path('live') / str(session.pk) / f'{event_id}.jpg'
    dest = Path(settings.MEDIA_ROOT) / ref
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        path.replace(dest)                               # 임시 파일을 그대로 옮김
    except OSError:
        log.exception('증빙 사진 저장 실패 event=%s session=%s', event_id, session.pk)
        return None
    return str(ref)


# ------------------------------------------------------------ API-20 종료 · API-21 카메라 상태
def end_session(session):
    now = timezone.now()
    if not _running(session).update(status=SessionStatus.ENDED, ended_at=now):
        raise ServiceError(409, 'SESSION_ALREADY_ENDED', '이미 종료된 검사입니다')
    session.refresh_from_db()
    return session


def change_camera_status(session, camera_status):
    with transaction.atomic():
        if not _running(session).update(camera_status=camera_status):
            raise ServiceError(409, 'SESSION_NOT_RUNNING', '종료된 검사입니다')
        if camera_status == CameraStatus.CONNECTED:
            Device.objects.filter(pk=session.device_id).update(last_connected_at=timezone.now())
    session.refresh_from_db()
    return session


def _running(session):
    return LiveSession.objects.filter(pk=session.pk, status=SessionStatus.RUNNING)
