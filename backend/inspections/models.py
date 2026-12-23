"""
[STEP 1 · 3회차] ai_model, device, inspection_job, live_session, inference_event, detection_result
근거: 03 테이블명세서 2~5절(컬럼·제약), 9절(모델 대응·코드 옮기는 규칙), 03_01 3.2절(허용값)
"""
import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class JobStatus(models.TextChoices):
    PROCESSING = 'PROCESSING'
    SUCCESS = 'SUCCESS'
    FAILED = 'FAILED'


class Decision(models.TextChoices):
    OK = 'OK'
    NG = 'NG'
    UNKNOWN = 'UNKNOWN'


class SourceMode(models.TextChoices):
    PHOTO = 'PHOTO'
    LIVE = 'LIVE'


class ConfigStatus(models.TextChoices):
    READY = 'READY'
    NOT_READY = 'NOT_READY'


class SessionStatus(models.TextChoices):   # 03 DR-06: 일시정지 없음, NG가 나와도 RUNNING 유지
    RUNNING = 'RUNNING'
    ENDED = 'ENDED'


class CameraStatus(models.TextChoices):
    CONNECTED = 'CONNECTED'
    DISCONNECTED = 'DISCONNECTED'


# ------------------------------------------------------------------ 2. ai_model
class AiModel(models.Model):
    model_key = models.CharField(max_length=100)
    model_version = models.CharField(max_length=50)
    artifact_ref = models.CharField(max_length=255)
    class_map = models.JSONField()
    rule_version = models.CharField(max_length=50)
    model_config = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    applied_at = models.DateTimeField(null=True, blank=True)
    training_info = models.JSONField(null=True, blank=True)
    is_active = models.BooleanField(default=False)

    class Meta:
        db_table = 'ai_model'
        constraints = [
            models.UniqueConstraint(fields=['model_key', 'model_version', 'rule_version'],
                                    name='ai_model_key_version_rule_uk'),
            # 03 2절 '부분 UNIQUE (제안)': model_key별 is_active = true는 1행만
            models.UniqueConstraint(fields=['model_key'], condition=Q(is_active=True),
                                    name='ai_model_one_active'),
        ]


# ------------------------------------------------------------------ T03 device
class Device(models.Model):
    """카메라 1대. 연결 주소·비밀번호는 DB가 아니라 서버 설정에 둔다"""
    camera_ref = models.CharField(max_length=50, unique=True)
    display_ref = models.CharField(max_length=100)
    config_status = models.CharField(max_length=20, choices=ConfigStatus.choices,
                                     default=ConfigStatus.NOT_READY)
    last_connected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'device'
        constraints = [
            models.CheckConstraint(condition=Q(config_status__in=ConfigStatus.values),
                                   name='device_config_status_valid'),
        ]


# ------------------------------------------------------------ 3. inspection_job
class InspectionJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request_id = models.CharField(max_length=64)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    task = models.CharField(max_length=20, default='inspection')
    source_mode = models.CharField(max_length=10, default='PHOTO')
    input_ref = models.TextField()
    image_hash = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=JobStatus.choices, default=JobStatus.PROCESSING)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    durations_ms = models.JSONField(null=True, blank=True)
    # [문서-S1-04] 03_01 3.2절엔 error_code 허용값 5개가 있는데 03 3절 제약 표엔 CHECK가 없음 → 03 기준으로 CHECK 안 넣음
    error_code = models.CharField(max_length=50, null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)
    retry_of_job = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True,
                                     related_name='retries')
    # [문서-S1-03] Job과 Event가 둘 다 ai_model을 FK로 가짐 → 서로 다른 모델을 가리켜도 DB가 못 막음
    ai_model = models.ForeignKey(AiModel, on_delete=models.PROTECT)

    class Meta:
        db_table = 'inspection_job'
        indexes = [
            models.Index(fields=['user', 'created_at'], name='job_user_created_idx'),
            models.Index(fields=['status', 'created_at'], name='job_status_created_idx'),
        ]
        constraints = [
            models.UniqueConstraint(fields=['user', 'request_id'], name='job_user_request_uk'),
            models.CheckConstraint(condition=Q(source_mode='PHOTO'), name='job_source_mode_valid'),
            models.CheckConstraint(condition=Q(status__in=JobStatus.values), name='job_status_valid'),
            models.CheckConstraint(condition=~Q(status='FAILED') | Q(error_code__isnull=False),
                                   name='job_failed_has_error_code'),
            models.CheckConstraint(condition=Q(status='PROCESSING') | Q(finished_at__isnull=False),
                                   name='job_done_has_finished_at'),
            models.CheckConstraint(condition=Q(finished_at__isnull=True) | Q(finished_at__gte=F('created_at')),
                                   name='job_finished_after_created'),
        ]


# ------------------------------------------------------------ T07 live_session
class LiveSession(models.Model):
    """실시간 검사 [시작]~[종료] 1회. 작업자당 RUNNING 1개는 DB가 아니라 API-17에서 확인 (03 4.2절)"""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    device = models.ForeignKey(Device, on_delete=models.PROTECT)
    ai_model = models.ForeignKey(AiModel, on_delete=models.PROTECT)
    status = models.CharField(max_length=10, choices=SessionStatus.choices, default=SessionStatus.RUNNING)
    camera_status = models.CharField(max_length=20, choices=CameraStatus.choices,
                                     default=CameraStatus.CONNECTED)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'live_session'
        constraints = [
            models.UniqueConstraint(fields=['device'], condition=Q(status='RUNNING'),
                                    name='session_one_running_per_device'),
            models.CheckConstraint(condition=Q(status__in=SessionStatus.values), name='session_status_valid'),
            models.CheckConstraint(condition=Q(camera_status__in=CameraStatus.values),
                                   name='session_camera_status_valid'),
            models.CheckConstraint(condition=Q(status='RUNNING') | Q(ended_at__isnull=False),
                                   name='session_done_has_ended_at'),
            models.CheckConstraint(condition=Q(ended_at__isnull=True) | Q(ended_at__gte=F('started_at')),
                                   name='session_ended_after_started'),
        ]


# ----------------------------------------------------------- 4. inference_event
class InferenceEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # 사진 검사는 job, 실시간 검사는 session. 둘 중 하나만 값이 있음 (03 DR-01)
    job = models.OneToOneField(InspectionJob, on_delete=models.PROTECT, null=True, blank=True)
    session = models.ForeignKey(LiveSession, on_delete=models.PROTECT, null=True, blank=True)
    image_hash = models.CharField(max_length=64, null=True, blank=True)      # 실시간은 NULL
    inference_ms = models.FloatField()
    task = models.CharField(max_length=20, default='inspection')
    source_mode = models.CharField(max_length=10, choices=SourceMode.choices, default=SourceMode.PHOTO)
    input_ref = models.TextField(null=True, blank=True)                      # 실시간은 NULL
    result_ref = models.CharField(max_length=255, null=True, blank=True)
    ai_model = models.ForeignKey(AiModel, on_delete=models.PROTECT)    # [문서-S1-03]
    model_version = models.CharField(max_length=50)
    rule_version = models.CharField(max_length=50)
    predicted_label = models.CharField(max_length=100, null=True, blank=True)
    confidence = models.FloatField(null=True, blank=True)
    ai_decision = models.CharField(max_length=8, choices=Decision.choices)
    reasons = models.JSONField(default=list)
    details = models.JSONField(null=True, blank=True)
    detection_count = models.IntegerField()
    image_width = models.IntegerField()
    image_height = models.IntegerField()
    occurred_at = models.DateTimeField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'inference_event'
        indexes = [models.Index(fields=['ai_model', 'occurred_at'], name='event_model_occurred_idx')]
        constraints = [
            models.CheckConstraint(condition=Q(ai_decision__in=Decision.values), name='event_ai_decision_valid'),
            models.CheckConstraint(
                condition=(Q(job__isnull=False) & Q(session__isnull=True))
                | (Q(job__isnull=True) & Q(session__isnull=False)),
                name='event_job_or_session'),
            models.CheckConstraint(condition=Q(confidence__isnull=True) | (Q(confidence__gte=0) & Q(confidence__lte=1)),
                                   name='event_confidence_0_1'),
            models.CheckConstraint(condition=Q(detection_count__gte=0) & Q(image_width__gt=0) & Q(image_height__gt=0),
                                   name='event_counts_sizes_valid'),
            models.CheckConstraint(condition=Q(source_mode__in=SourceMode.values), name='event_source_mode_valid'),
        ]


# ---------------------------------------------------------- 5. detection_result
class DetectionResult(models.Model):
    event = models.ForeignKey(InferenceEvent, on_delete=models.PROTECT, related_name='detections')
    detection_index = models.IntegerField()
    class_id = models.IntegerField()
    class_label = models.CharField(max_length=50)
    confidence = models.FloatField()
    bbox = models.JSONField()

    class Meta:
        db_table = 'detection_result'
        constraints = [
            models.UniqueConstraint(fields=['event', 'detection_index'], name='detection_event_index_uk'),
        ]
