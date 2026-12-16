"""
[STEP 2 · 4회차] 입력 검증 + 응답 JSON 모양 (04 API-08·09·10·11·12)
"""
from datetime import timezone as dt_tz

from rest_framework import serializers

from .models import DetectionResult, InferenceEvent, InspectionJob


class UTCDateTimeField(serializers.DateTimeField):
    """04 1절: 응답 시각은 ISO 8601 UTC('Z'). settings TIME_ZONE이 Asia/Seoul이라
    DRF 기본은 +09:00으로 내보내므로 여기서 UTC로 바꾼다."""
    def to_representation(self, value):
        if value is None:
            return None
        return value.astimezone(dt_tz.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- 입력
class InspectionCreateSerializer(serializers.Serializer):
    """API-08 multipart: image + request_id(최대 64자)"""
    image = serializers.FileField()
    request_id = serializers.CharField(max_length=64)


class RetrySerializer(serializers.Serializer):
    """API-12: 새 request_id"""
    request_id = serializers.CharField(max_length=64)


# ---------------------------------------------------------------- 응답
class DetectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetectionResult
        fields = ['detection_index', 'class_id', 'class_label', 'confidence', 'bbox']


class ResultSerializer(serializers.ModelSerializer):
    event_id = serializers.UUIDField(source='id')
    image_url = serializers.SerializerMethodField()
    detections = DetectionSerializer(many=True)

    class Meta:
        model = InferenceEvent
        fields = ['event_id', 'ai_decision', 'final_decision', 'reasons', 'model_version',
                  'rule_version', 'image_url', 'image_width', 'image_height',
                  'detection_count', 'detections']

    def get_image_url(self, obj):
        return f'/api/inspections/{obj.job_id}/image/'


class JobSerializer(serializers.ModelSerializer):
    """API-09 응답 모양. API-08·10·12도 같은 모양을 씀"""
    job_id = serializers.UUIDField(source='id')
    message = serializers.CharField(source='error_message', allow_null=True, read_only=True)
    retry_of_job_id = serializers.UUIDField(allow_null=True)
    result = serializers.SerializerMethodField()
    created_at = UTCDateTimeField()
    finished_at = UTCDateTimeField(allow_null=True)

    class Meta:
        model = InspectionJob
        fields = ['job_id', 'request_id', 'status', 'created_at', 'finished_at',
                  'retry_of_job_id', 'error_code', 'message', 'result']

    def get_result(self, job):
        if job.status != 'SUCCESS':
            return None                              # 처리 중·FAILED → null
        return ResultSerializer(job.inferenceevent).data
