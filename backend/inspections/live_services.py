"""
실시간 검사 업무 처리 (04 API-17~21, 03 T05·T07)
- 접수(Django): 프레임을 임시 파일로 저장 → Redis 등록 → 202 + event_id
- 추론(워커)  : AI 호출 → 판정 → inference_event 저장. 판정 규칙은 사진 검사(services.py)와 같음
- AI 오류·시간 초과면 결과를 저장하지 않고 다음 프레임을 처리 (03 DR-03)
"""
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
from .models import (CameraStatus, Decision, DetectionResult, Device, InferenceEvent,
                     LiveSession, SessionStatus, SourceMode)
from .services import ServiceError, log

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
def submit_frame(session, upload, captured_at):
    """반환: event_id. 워커가 이 값을 inference_event.id로 저장"""
    if session.status != SessionStatus.RUNNING:
        raise ServiceError(409, 'SESSION_NOT_RUNNING', '종료된 검사입니다')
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
        run_live_frame.delay(event_id, session.pk, captured_at.isoformat())
    except (BrokerError, RedisError) as e:
        path.unlink(missing_ok=True)
        raise ServiceError(503, 'QUEUE_UNAVAILABLE', '작업 대기열에 연결할 수 없습니다') from e
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return event_id


def frame_path(event_id):
    return Path(settings.MEDIA_ROOT) / TMP_DIR / f'{event_id}.jpg'


# ------------------------------------------------------------ 워커: AI 호출 ~ 저장
def process_frame(event_id, session, captured_at):
    """임시 프레임은 성공·실패와 관계없이 지움"""
    path = frame_path(event_id)
    try:
        # call_ai·validate_ai_response의 job 자리에 event_id를 넣음 (04 API-13)
        ref = SimpleNamespace(id=event_id, request_id=event_id)
        model = session.ai_model
        try:
            resp = call_ai(path, ref, model)
            services.validate_ai_response(resp, ref, model)
        except tuple(services.AI_FAIL_MAP) as e:
            log.info('실시간 AI 단계 실패 event=%s session=%s code=%s',
                     event_id, session.pk, services.AI_FAIL_MAP[type(e)][0])
            return
        save_live_result(event_id, session, resp, captured_at, path)
    finally:
        path.unlink(missing_ok=True)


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
