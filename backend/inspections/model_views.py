"""AI 모델 조회 API (04 API-27·28). 실시간 검사만 집계"""
from datetime import timedelta

from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsActiveAccount, IsAdminRole

from .model_serializers import AiModelSerializer, DistributionQuerySerializer
from .models import AiModel, Decision, InferenceEvent, SourceMode


class AiModelViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsAdminRole]

    # API-27 GET /api/models/
    def list(self, request):
        live = Count('inferenceevent', filter=Q(inferenceevent__source_mode=SourceMode.LIVE))
        # 적용 중 → 이전(최근 적용순) → 후보
        models = AiModel.objects.annotate(inspection_count=live).order_by(
            '-is_active', F('applied_at').desc(nulls_last=True), '-id')
        return Response({'results': AiModelSerializer(models, many=True).data})

    # API-28 GET /api/models/distribution/?days=30
    @action(detail=False, methods=['get'])
    def distribution(self, request):
        s = DistributionQuerySerializer(data=request.query_params)
        s.is_valid(raise_exception=True)
        days = s.validated_data['days']
        today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)       # KST 0시
        rows = InferenceEvent.objects.filter(
            source_mode=SourceMode.LIVE, occurred_at__gte=today - timedelta(days=days - 1),
        ).values('model_version').annotate(
            total=Count('id'), **{d.lower(): Count('id', filter=Q(ai_decision=d)) for d in Decision.values},
        ).order_by('model_version')
        return Response({'days': days, 'results': [{
            **row, 'failed': None,                         # 실시간은 실패를 저장하지 않음
            'unknown_rate': round(row['unknown'] / row['total'] * 100, 1),
        } for row in rows]})
