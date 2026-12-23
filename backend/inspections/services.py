"""
[STEP 2 · 4회차] 검사 업무 처리 (views.py는 요청·응답만, 업무는 여기서)
근거
- 처리 순서: 01 기능정의서 FR-O02 처리 ①~⑦, 04 API-08
- 트랜잭션: 03 테이블명세서 8절 (AI 호출은 트랜잭션 밖)
- 재전송 규칙: 03_01 5절 / 판정 규칙: 03_01 6절 / 끊긴 Job 정리: 03_01 4.1절
- 실패 응답: 04 1.1절 'AI 검사 실패 응답'
"""
import hashlib
import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError
from PIL import Image, UnidentifiedImageError
from redis.exceptions import RedisError

from .ai_client import AiResponseInvalid, AiTimeout, AiUnavailable, call_ai
from .metrics import STAGE                                          # [12-5] 구간별 시간
from .models import (AiModel, DetectionResult, InferenceEvent,
                     InspectionJob, JobStatus)

log = logging.getLogger('inspections')

MAX_BYTES = 10 * 1024 * 1024        # 04 API-08 파일 규칙 (제안)
MIN_PX, MAX_PX = 32, 8000
STALE_AFTER = timedelta(minutes=2)   # 03_01 4.1절 (제안)
MODEL_KEY = 'kimchi'                 # 03 2절: P0는 model_key 하나


# ------------------------------------------------------------ [구간 로그] 목록은 log.md
def log_event(event, job_id, **values):
    """event=... job_id=... 이름=값 한 줄. 시각은 KST, 시간(_ms)은 ms"""
    parts = [f'event={event}', f'job_id={job_id}']
    for k, v in values.items():
        if hasattr(v, 'isoformat'):
            v = timezone.localtime(v).isoformat(timespec='milliseconds')
        elif isinstance(v, float):
            v = round(v, 1)
        parts.append(f'{k}={"-" if v is None else v}')
    log.info(' '.join(parts))


# ------------------------------------------------------------ 오류 → HTTP 응답
@dataclass
class ServiceError(Exception):
    http: int
    error_code: str
    message: str
    job: InspectionJob | None = None
    request_id: str | None = None


# AI 단계 실패 → (Job.error_code, HTTP) : 04 1.1절 표
AI_FAIL_MAP = {
    AiUnavailable: ('AI_UNAVAILABLE', 503, 'AI 검사 서버에 연결할 수 없습니다'),
    AiTimeout: ('AI_TIMEOUT', 504, 'AI 검사 응답 시간이 초과되었습니다'),
    AiResponseInvalid: ('AI_RESPONSE_INVALID', 503, 'AI 검사 결과가 올바르지 않습니다'),
}


# ------------------------------------------------------------------ ① 파일 검증
def validate_image(upload):
    if upload is None:
        raise ServiceError(400, 'VALIDATION_ERROR', '검사할 사진을 선택하세요')
    if upload.size > MAX_BYTES:
        raise ServiceError(400, 'FILE_TOO_LARGE', 'JPEG·PNG, 10MB 이하만 가능합니다')
    try:
        img = Image.open(upload)
        img.verify()                              # 확장자가 아니라 내용으로 확인
        fmt = img.format
        w, h = img.size
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ServiceError(400, 'INVALID_IMAGE', 'JPEG·PNG, 10MB 이하만 가능합니다')
    finally:
        upload.seek(0)
    if fmt not in ('JPEG', 'PNG'):
        raise ServiceError(400, 'INVALID_IMAGE', 'JPEG·PNG, 10MB 이하만 가능합니다')
    if not (MIN_PX <= w <= MAX_PX and MIN_PX <= h <= MAX_PX):
        raise ServiceError(400, 'INVALID_IMAGE', '사진 크기는 가로·세로 32~8000px이어야 합니다')
    return 'jpg' if fmt == 'JPEG' else 'png'


def sha256_of(upload):
    h = hashlib.sha256()
    for chunk in upload.chunks():
        h.update(chunk)
    upload.seek(0)
    return h.hexdigest()


# ----------------------------------------------------------- 끊긴 Job 정리 (4.1)
def fail_stale_jobs(user):
    """접수 후 2분 지난 본인 PROCESSING Job → FAILED·INTERRUPTED (조회 API가 호출)"""
    now = timezone.now()
    return InspectionJob.objects.filter(
        user=user, status=JobStatus.PROCESSING, created_at__lt=now - STALE_AFTER
    ).update(status=JobStatus.FAILED, error_code='INTERRUPTED',
             error_message='처리 중 끊겼습니다', finished_at=now)


# --------------------------------------------------------------- 재전송 판단 (5절)
def _existing_job(user, request_id, image_hash):
    job = InspectionJob.objects.filter(user=user, request_id=request_id).first()
    if job is None:
        return None
    if job.image_hash != image_hash:
        raise ServiceError(409, 'REQUEST_CONFLICT', '이미 다른 사진에 사용한 요청입니다',
                           request_id=request_id)
    return job


def _active_model():
    model = AiModel.objects.filter(model_key=MODEL_KEY, is_active=True).first()
    if model is None:
        raise ServiceError(503, 'NO_ACTIVE_MODEL', '검사 서비스 준비 중입니다')
    return model


# ------------------------------------------------------------ API-08 사진 검사
def submit_inspection(user, upload, request_id, request_start=None):
    """반환: (http_status, job)  /  실패: ServiceError"""
    t0 = time.perf_counter()
    request_start = request_start or timezone.now()
    receive_ms = (timezone.now() - request_start).total_seconds() * 1000
    ext = validate_image(upload)                                   # 1
    image_hash = sha256_of(upload)                                 # 2
    job = _existing_job(user, request_id, image_hash)
    if job:
        return 200, job                                            # 같은 요청 재전송
    model = _active_model()

    t1 = time.perf_counter()
    # ③ 원본 저장 + ④ Job 생성(PROCESSING)·commit
    now = timezone.now()
    job = InspectionJob(request_id=request_id, user=user, image_hash=image_hash,
                        ai_model=model, started_at=now)
    rel = Path('inspections') / now.strftime('%Y/%m/%d') / f'{job.id.hex}.{ext}'
    path = Path(settings.MEDIA_ROOT) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'wb') as f:
        for chunk in upload.chunks():
            f.write(chunk)
    job.input_ref = str(rel)
    t2 = time.perf_counter()
    try:
        with transaction.atomic():
            job.save(force_insert=True)
    except IntegrityError:                                         # 동시에 두 번 도착
        path.unlink(missing_ok=True)
        job = _existing_job(user, request_id, image_hash)
        return 200, job

    t3 = time.perf_counter()
    log_event('request_accepted', job.id, request_start=request_start, receive_ms=receive_ms,
              validate_ms=(t1 - t0) * 1000, save_file_ms=(t2 - t1) * 1000,
              create_job_ms=(t3 - t2) * 1000, accept_total_ms=receive_ms + (t3 - t0) * 1000)
    return _dispatch(job, model)                                   # 5~7


# ------------------------------------------------------------ API-12 재검사
def retry_inspection(user, original, request_id):
    if original.status != JobStatus.FAILED:
        raise ServiceError(409, 'JOB_NOT_FAILED', '재검사할 수 없는 상태입니다', job=original)
    dup = InspectionJob.objects.filter(user=user, request_id=request_id).first()
    if dup:
        if dup.retry_of_job_id == original.id:
            return 200, dup
        raise ServiceError(409, 'REQUEST_CONFLICT', '이미 사용한 요청입니다', request_id=request_id)
    model = _active_model()
    job = InspectionJob(request_id=request_id, user=user, image_hash=original.image_hash,
                        input_ref=original.input_ref, ai_model=model, started_at=timezone.now(),
                        retry_of_job=original)
    try:
        with transaction.atomic():
            job.save(force_insert=True)
    except IntegrityError:
        dup = InspectionJob.objects.get(user=user, request_id=request_id)
        if dup.retry_of_job_id == original.id:
            return 200, dup
        raise ServiceError(409, 'REQUEST_CONFLICT', '이미 사용한 요청입니다', request_id=request_id)
    return _dispatch(job, model)


# ---------------------------------------------- [비동기] ⑤~⑦ 실행: 바로 or 워커
def job_image_path(job):
    """Job의 원본 사진 위치 (MEDIA_ROOT/input_ref)"""
    return Path(settings.MEDIA_ROOT) / job.input_ref


def _dispatch(job, model):
    """API-08·12 공통. 반환: (http_status, job)
    - INSPECTION_ASYNC=True : commit 뒤 Redis에 등록 → 202 PROCESSING (워커가 ⑤~⑦)
      등록 실패(Redis 연결 불가) → Job FAILED 저장, 503 QUEUE_UNAVAILABLE
    - False                 : 지금 바로 ⑤~⑦ → 201 결과
    """
    if settings.INSPECTION_ASYNC:
        from .tasks import run_inspection      # tasks.py가 services를 import → 순환 방지
        # Job은 호출 전에 이미 commit됨 (워커가 아직 저장 안 된 Job을 찾지 않음)
        # on_commit을 쓰지 않고 바로 등록 → 등록 실패를 여기서 잡아 503으로 응답
        t0 = time.perf_counter()
        try:
            run_inspection.delay(str(job.id))
        except (BrokerError, RedisError) as e:
            code, msg = 'QUEUE_UNAVAILABLE', '작업 대기열에 연결할 수 없습니다'
            log_event('queue_failed', job.id, error_code=code,
                      enqueue_ms=(time.perf_counter() - t0) * 1000)
            fail_job(job, code, msg)
            raise ServiceError(503, code, msg, job=job, request_id=job.request_id) from e
        log_event('job_queued', job.id, enqueue_ms=(time.perf_counter() - t0) * 1000)
        return 202, job
    _run_and_save(job, model, job_image_path(job))
    return 201, job


# --------------------------------------------------------- ⑤ AI 호출 ~ ⑦ 저장
def _run_and_save(job, model, image_path, queue_wait_ms=None):
    """[구간 로그] 시작·끝 로그를 남기고 _run_steps 실행. 실패(예외)해도 끝 로그는 남음"""
    ms = {'queue_wait_ms': queue_wait_ms, 'ai_http_ms': None, 'inference_ms': None, 'db_save_ms': None}
    log_event('inspection_started', job.id, start=timezone.now(), queue_wait_ms=queue_wait_ms)
    try:
        _run_steps(job, model, image_path, ms)
    finally:
        _log_finished(job, ms)


def _log_finished(job, ms):
    status, code, end = job.status, job.error_code, job.finished_at
    if status == JobStatus.PROCESSING:        # 조회 API가 먼저 INTERRUPTED 처리했을 수 있음 → DB 값 확인
        try:
            status, code, end = InspectionJob.objects.values_list(
                'status', 'error_code', 'finished_at').get(pk=job.pk)
        except Exception:                     # 로그 때문에 원래 오류가 가려지지 않게
            pass
    end = end or timezone.now()
    log_event('inspection_finished', job.id, status=status, error_code=code,
              job_created=job.created_at, end=end, **ms,
              total_ms=(end - job.created_at).total_seconds() * 1000)


def _run_steps(job, model, image_path, ms):
    t0 = time.perf_counter()
    try:
        resp = call_ai(image_path, job, model)                    # 트랜잭션 밖
        validate_ai_response(resp, job, model)
    except tuple(AI_FAIL_MAP) as e:
        ms['ai_http_ms'] = (time.perf_counter() - t0) * 1000
        code, http, msg = AI_FAIL_MAP[type(e)]
        fail_job(job, code, msg)
        raise ServiceError(http, code, msg, job=job, request_id=job.request_id)
    ai_ms = (time.perf_counter() - t0) * 1000
    ms.update(ai_http_ms=ai_ms, inference_ms=resp['inference_ms'])
    STAGE.labels('ai_http').observe(ai_ms / 1000)                  # [12-5] L05

    decision, reasons, top_label, top_conf = decide(resp, model)   # ⑥ 판정
    try:
        t1 = time.perf_counter()
        save_result(job, model, resp, decision, reasons, top_label, top_conf, ai_ms)  # ⑦
        db_save = time.perf_counter() - t1
        ms['db_save_ms'] = db_save * 1000
        STAGE.labels('db_save').observe(db_save)                   # [12-5] L08
    except Exception:
        log.exception('결과 저장 실패 job=%s', job.id)
        fail_job(job, 'SAVE_FAILED', '결과 저장에 실패했습니다')
        raise                                                      # → Django 기본 500


def fail_job(job, code, message):
    with transaction.atomic():
        InspectionJob.objects.filter(pk=job.pk, status=JobStatus.PROCESSING).update(
            status=JobStatus.FAILED, error_code=code, error_message=message,
            finished_at=timezone.now())
    job.refresh_from_db()


def validate_ai_response(resp, job, model):
    """04 API-13 응답 검증: 버전, class_id, bbox 범위"""
    try:
        if resp.get('model_version') != model.model_version:
            raise AiResponseInvalid('모델 버전 불일치')
        w, h = int(resp['image_width']), int(resp['image_height'])
        if w <= 0 or h <= 0:
            raise AiResponseInvalid('이미지 크기 오류')
        for d in resp['detections']:
            if str(d['class_id']) not in model.class_map:
                raise AiResponseInvalid(f'없는 class_id {d["class_id"]}')
            if not 0 <= float(d['confidence']) <= 1:
                raise AiResponseInvalid('confidence 범위 밖')
            x1, y1, x2, y2 = d['bbox']
            if not (0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h):
                raise AiResponseInvalid('bbox 범위 밖')
    except (KeyError, TypeError, ValueError) as e:
        raise AiResponseInvalid(f'응답 형식 오류: {e}')


def decide(resp, model):
    """03_01 6절 판정 규칙 (위에서부터 차례로)"""
    cfg = model.model_config
    ng_classes = set(cfg['ng_classes'])
    th, lower = cfg['ng_threshold'], cfg['unknown_lower']
    dets = resp['detections']
    top = max(dets, key=lambda d: d['confidence'], default=None)
    top_label = model.class_map[str(top['class_id'])] if top else None
    top_conf = top['confidence'] if top else None

    if not resp.get('input_valid', True):
        return 'UNKNOWN', ['INPUT_INVALID'], top_label, top_conf
    ng = [d for d in dets if d['class_id'] in ng_classes]
    if any(d['confidence'] >= th for d in ng):
        return 'NG', ['FOREIGN_OBJECT'], top_label, top_conf
    if any(lower <= d['confidence'] < th for d in ng):
        return 'UNKNOWN', ['LOW_CONFIDENCE'], top_label, top_conf
    return 'OK', [], top_label, top_conf


def save_result(job, model, resp, decision, reasons, top_label, top_conf, ai_ms):
    with transaction.atomic():
        # 아직 PROCESSING인지 다시 확인 (같은 Job 두 번 저장 방지)
        fresh = InspectionJob.objects.get(pk=job.pk)
        if fresh.status != JobStatus.PROCESSING:
            return
        dets = resp['detections']
        event = InferenceEvent.objects.create(
            job=job, image_hash=job.image_hash, inference_ms=resp['inference_ms'],
            input_ref=job.input_ref, ai_model=model, model_version=model.model_version,
            rule_version=model.rule_version, predicted_label=top_label, confidence=top_conf,
            ai_decision=decision, reasons=reasons,
            detection_count=len(dets), image_width=resp['image_width'],
            image_height=resp['image_height'], occurred_at=job.created_at)
        DetectionResult.objects.bulk_create([
            DetectionResult(event=event, detection_index=i, class_id=d['class_id'],
                            class_label=model.class_map[str(d['class_id'])],
                            confidence=d['confidence'], bbox=d['bbox'])
            for i, d in enumerate(dets)
        ])
        now = timezone.now()
        InspectionJob.objects.filter(pk=job.pk).update(
            status=JobStatus.SUCCESS, finished_at=now,
            durations_ms={'ai_http': round(ai_ms, 1), 'inference': resp['inference_ms'],
                          'total': round((now - job.started_at).total_seconds() * 1000, 1)})
    job.refresh_from_db()
