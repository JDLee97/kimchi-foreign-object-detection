"""현황·집계 API (04 API-22~26). 업무 처리는 services.py"""
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsActiveAccount, IsAdminRole

from . import services
from .models import PipelineRun, RunStatus
from .serializers import (LatestSuccessSerializer, RunCreatedSerializer, RunCreateSerializer,
                          RunDetailSerializer, RunFilterSerializer, RunRowSerializer)


class DashboardQuerySerializer(serializers.Serializer):
    """KST 날짜. 없으면 오늘"""
    date = serializers.DateField(input_formats=['%Y-%m-%d'], default=timezone.localdate)

    def validate_date(self, value):
        if value.year < 2000:                              # 7일 전 계산이 불가능한 날짜 (0001-01-01 등)
            raise serializers.ValidationError('2000년 이후 날짜를 입력하세요')
        return value


class DashboardView(APIView):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsAdminRole]

    # API-22 GET /api/dashboard/daily/?date=
    def get(self, request):
        s = DashboardQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        return Response(services.daily_dashboard(s.validated_data['date']))


class PipelineRunViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsAdminRole]
    queryset = PipelineRun.objects.select_related('retry_of_run')
    lookup_field = 'run_id'
    lookup_value_converter = 'uuid'

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)          # 권한 확인 뒤
        services.fail_stale_runs()

    def handle_exception(self, exc):
        if isinstance(exc, services.PipelineError):
            return Response({'error_code': exc.error_code, 'message': exc.message}, status=exc.http)
        return super().handle_exception(exc)

    # API-23 POST /api/pipeline-runs/
    def create(self, request):
        s = RunCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        run = services.start_run(**s.validated_data['scope'])
        return Response(RunCreatedSerializer(run).data, status=202)

    # API-24 GET /api/pipeline-runs/?status=
    def list(self, request):
        s = RunFilterSerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        runs = self.get_queryset().order_by('-started_at', '-pk')
        latest = runs.filter(status=RunStatus.SUCCESS).order_by('-ended_at').first()
        return Response({'latest_success': LatestSuccessSerializer(latest).data if latest else None,
                         'results': RunRowSerializer(runs.filter(**s.validated_data), many=True).data})

    # API-25 GET /api/pipeline-runs/{run_id}/
    def retrieve(self, request, run_id=None):
        return Response(RunDetailSerializer(self.get_object()).data)

    # API-26 POST /api/pipeline-runs/{run_id}/retry/
    @action(detail=True, methods=['post'])
    def retry(self, request, run_id=None):
        origin = self.get_object()
        run = services.retry_run(origin)
        return Response({'run_id': run.run_id, 'retry_of_run_id': origin.run_id, 'status': run.status}, status=202)
