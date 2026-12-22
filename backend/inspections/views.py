"""
[STEP 2 · 4회차] 검사 API (04 API-08~12, 15)
views.py는 '요청 받기 → Serializer 검증 → services 호출 → 응답'만 한다.
"""
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

from accounts.permissions import IsActiveAccount, IsOperator
from rest_framework.response import Response

from . import services
from .models import InspectionJob
from .serializers import InspectionCreateSerializer, JobSerializer, RetrySerializer

KST = ZoneInfo('Asia/Seoul')


def error_response(e: services.ServiceError):
    """04 1.1절 오류 형식. job_id는 AI 단계 실패일 때만 있음"""
    body = {'error_code': e.error_code, 'message': e.message}
    if e.request_id:
        body['request_id'] = e.request_id
    body['job_id'] = str(e.job.id) if e.job else None
    return Response(body, status=e.http)


class InspectionViewSet(viewsets.GenericViewSet):
    serializer_class = JobSerializer
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]   # [STEP 3] 04 1.2절
    parser_classes = [MultiPartParser, JSONParser]
    lookup_value_regex = '[0-9a-f-]{32,36}'

    def get_queryset(self):
        # 소유자 확인 = 조회 범위로 막음 (04 1.2절). 남의 Job은 404
        return InspectionJob.objects.filter(user=self.request.user)

    # API-08 POST /api/inspections/
    def create(self, request):
        request_start = timezone.now()                    # [구간 로그] 추론 요청 시작 시각
        s = InspectionCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            code, job = services.submit_inspection(
                request.user, s.validated_data['image'], s.validated_data['request_id'],
                request_start=request_start)
        except services.ServiceError as e:
            return error_response(e)
        return Response(JobSerializer(job).data, status=code)

    # API-09 GET /api/inspections/{id}/
    def retrieve(self, request, pk=None):
        services.fail_stale_jobs(request.user)
        return Response(JobSerializer(self.get_object()).data)

    # API-10 GET /api/inspections/current/
    @action(detail=False, methods=['get'])
    def current(self, request):
        services.fail_stale_jobs(request.user)
        start, end = self._today_range()
        job = self.get_queryset().filter(created_at__gte=start, created_at__lt=end) \
            .order_by('-created_at').first()
        return Response({'job': JobSerializer(job).data if job else None})

    # API-11 GET /api/inspections/today/
    @action(detail=False, methods=['get'])
    def today(self, request):
        services.fail_stale_jobs(request.user)
        start, end = self._today_range()
        c = self.get_queryset().filter(created_at__gte=start, created_at__lt=end).aggregate(
            total=Count('id'),
            ok=Count('id', filter=Q(status='SUCCESS', inferenceevent__ai_decision='OK')),
            ng=Count('id', filter=Q(status='SUCCESS', inferenceevent__ai_decision='NG')),
            unknown=Count('id', filter=Q(status='SUCCESS', inferenceevent__ai_decision='UNKNOWN')),
            failed=Count('id', filter=Q(status='FAILED')),
            in_progress=Count('id', filter=Q(status='PROCESSING')),
        )
        return Response({'date': start.date().isoformat(), 'timezone': 'Asia/Seoul', **c,
                         'as_of': timezone.now().strftime('%Y-%m-%dT%H:%M:%SZ')})

    # API-12 POST /api/inspections/{id}/retry/
    @action(detail=True, methods=['post'])
    def retry(self, request, pk=None):
        original = self.get_object()
        s = RetrySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            code, job = services.retry_inspection(request.user, original,
                                                  s.validated_data['request_id'])
        except services.ServiceError as e:
            return error_response(e)
        return Response(JobSerializer(job).data, status=code)

    # API-15 GET /api/inspections/{id}/image/
    @action(detail=True, methods=['get'])
    def image(self, request, pk=None):
        job = self.get_object()
        path = Path(settings.MEDIA_ROOT) / job.input_ref
        if not path.exists():
            raise Http404
        ctype = 'image/png' if path.suffix == '.png' else 'image/jpeg'
        return FileResponse(open(path, 'rb'), content_type=ctype)

    @staticmethod
    def _today_range():
        """KST 오늘 [00:00, 내일 00:00)"""
        today = timezone.now().astimezone(KST).date()
        start = datetime.combine(today, time.min, tzinfo=KST)
        return start, start + timedelta(days=1)
