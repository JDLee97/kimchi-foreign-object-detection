"""집계 입력 검증 + 응답 JSON 모양 (04 API-23~26)"""
from rest_framework import serializers

from inspections.serializers import UTCDateTimeField

from .aggregate import STAGES, read_report
from .models import PipelineRun, RunStatus

STAGE_KEYS = ('status', 'in', 'out', 'excluded', 'error')


# ---------------------------------------------------------------- 입력
class ScopeSerializer(serializers.Serializer):
    """KST 날짜. date_to가 오늘이면 기준 시각(2분 전) 이후 검사는 빠짐"""
    date_from = serializers.DateField(input_formats=['%Y-%m-%d'])
    date_to = serializers.DateField(input_formats=['%Y-%m-%d'])

    def validate(self, data):
        if data['date_from'] > data['date_to']:
            raise serializers.ValidationError('시작 날짜가 종료 날짜보다 늦습니다')
        return data


class RunCreateSerializer(serializers.Serializer):
    scope = ScopeSerializer()


class RunFilterSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=RunStatus.choices, required=False)


# ---------------------------------------------------------------- 응답
class RunCreatedSerializer(serializers.ModelSerializer):
    """API-23"""
    cutoff_at = UTCDateTimeField()
    started_at = UTCDateTimeField()

    class Meta:
        model = PipelineRun
        fields = ['run_id', 'status', 'scope', 'cutoff_at', 'started_at']


class LatestSuccessSerializer(serializers.ModelSerializer):
    cutoff_at = UTCDateTimeField()

    class Meta:
        model = PipelineRun
        fields = ['run_id', 'cutoff_at', 'output_dir', 'row_count']


class RunRowSerializer(serializers.ModelSerializer):
    """API-24 results"""
    started_at = UTCDateTimeField()
    ended_at = UTCDateTimeField()
    retry_of_run_id = serializers.UUIDField(source='retry_of_run.run_id', default=None)

    class Meta:
        model = PipelineRun
        fields = ['run_id', 'status', 'error_code', 'started_at', 'ended_at', 'retry_of_run_id']


class RunDetailSerializer(serializers.ModelSerializer):
    """API-25"""
    checkpoint = serializers.SerializerMethodField()
    quality = serializers.SerializerMethodField()

    class Meta:
        model = PipelineRun
        fields = ['run_id', 'status', 'error_code', 'checkpoint', 'quality', 'report_path']

    def get_checkpoint(self, run):
        # 내부용 값(이어진 Bronze 파일 번호)은 빼고 문서에 있는 값만. 시작 전 단계는 {}
        return {s: {k: v for k, v in run.checkpoint.get(s, {}).items() if k in STAGE_KEYS} for s in STAGES}

    def get_quality(self, run):
        return read_report(run.pk) if run.report_path else None      # 실행 중이면 report_path가 없음
