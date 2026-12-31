"""현황 API (04 API-22). 업무 처리는 services.py"""
from django.utils import timezone
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsActiveAccount, IsAdminRole

from . import services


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
