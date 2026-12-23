"""실시간 검사 입력 검증 + 응답 JSON 모양 (04 API-16~21)"""
from rest_framework import serializers

from .models import CameraStatus, DetectionResult, Device, InferenceEvent, LiveSession
from .serializers import UTCDateTimeField


# ---------------------------------------------------------------- 입력
class SessionStartSerializer(serializers.Serializer):
    device_id = serializers.PrimaryKeyRelatedField(queryset=Device.objects.all())


class FrameSerializer(serializers.Serializer):
    image = serializers.FileField()
    captured_at = serializers.DateTimeField()


class CameraStatusSerializer(serializers.Serializer):
    camera_status = serializers.ChoiceField(choices=CameraStatus.choices)


# ---------------------------------------------------------------- 응답
class DeviceSerializer(serializers.ModelSerializer):
    last_connected_at = UTCDateTimeField()
    in_use = serializers.BooleanField()

    class Meta:
        model = Device
        fields = ['id', 'camera_ref', 'display_ref', 'config_status', 'last_connected_at', 'in_use']


class LiveSessionSerializer(serializers.ModelSerializer):
    session_id = serializers.IntegerField(source='id')
    ai_model = serializers.SerializerMethodField()
    started_at = UTCDateTimeField()
    ended_at = UTCDateTimeField()

    class Meta:
        model = LiveSession
        fields = ['session_id', 'device_id', 'ai_model', 'status', 'camera_status', 'started_at', 'ended_at']

    def get_ai_model(self, s):
        return {'id': s.ai_model_id, 'model_version': s.ai_model.model_version}


class LiveDetectionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DetectionResult
        fields = ['detection_index', 'class_label', 'confidence', 'bbox']


class LiveEventSerializer(serializers.ModelSerializer):
    event_id = serializers.UUIDField(source='id')
    occurred_at = UTCDateTimeField()
    detections = LiveDetectionSerializer(many=True)

    class Meta:
        model = InferenceEvent
        fields = ['event_id', 'occurred_at', 'ai_decision', 'detection_count', 'detections', 'result_ref']
