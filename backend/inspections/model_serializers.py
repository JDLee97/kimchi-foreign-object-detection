"""AI 모델 조회의 입력 검증 + 응답 JSON 모양 (04 API-27·28)"""
from rest_framework import serializers

from .models import AiModel
from .serializers import UTCDateTimeField


class DistributionQuerySerializer(serializers.Serializer):
    """API-28"""
    days = serializers.IntegerField(min_value=1, max_value=365, default=30)


class AiModelSerializer(serializers.ModelSerializer):
    """API-27. artifact_ref, model_config 같은 내부 값은 내보내지 않음"""
    state = serializers.SerializerMethodField()
    inspection_count = serializers.IntegerField()          # annotate 값
    applied_at = UTCDateTimeField()

    class Meta:
        model = AiModel
        fields = ['id', 'model_key', 'model_version', 'state', 'training_info', 'inspection_count', 'applied_at']

    def get_state(self, model):
        if model.is_active:
            return 'ACTIVE'
        return 'PREVIOUS' if model.applied_at else 'CANDIDATE'
