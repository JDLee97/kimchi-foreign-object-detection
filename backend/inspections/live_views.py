"""실시간 검사 API (04 API-16~21). 업무 처리는 live_services.py"""
from django.db.models import Exists, OuterRef
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsActiveAccount, IsAdminRole, IsOperator

from . import live_services
from .live_serializers import (CameraStatusSerializer, DeviceSerializer, FrameSerializer,
                               LiveEventSerializer, LiveSessionSerializer, SessionStartSerializer)
from .models import Decision, Device, LiveSession, SessionStatus
from .serializers import UTCDateTimeField

utc = UTCDateTimeField().to_representation


class DeviceViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator | IsAdminRole]

    # API-16 GET /api/devices/
    def list(self, request):
        running = LiveSession.objects.filter(device=OuterRef('pk'), status=SessionStatus.RUNNING)
        devices = Device.objects.annotate(in_use=Exists(running)).order_by('id')
        return Response({'results': DeviceSerializer(devices, many=True).data})


class LiveSessionViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]
    lookup_value_regex = '[0-9]+'

    def get_queryset(self):
        # 남의 세션은 404 (04 3.4절)
        return LiveSession.objects.filter(user=self.request.user).select_related('ai_model')

    def handle_exception(self, exc):
        if isinstance(exc, live_services.ServiceError):
            return Response({'error_code': exc.error_code, 'message': exc.message}, status=exc.http)
        return super().handle_exception(exc)

    def _valid(self, serializer_class):
        s = serializer_class(data=self.request.data)
        s.is_valid(raise_exception=True)
        return s.validated_data

    # API-17 POST /api/live-sessions/
    def create(self, request):
        device = self._valid(SessionStartSerializer)['device_id']
        session = live_services.start_session(request.user, device)
        return Response(LiveSessionSerializer(session).data, status=201)

    # API-18 GET /api/live-sessions/current/
    @action(detail=False, methods=['get'])
    def current(self, request):
        session = live_services.current_session(request.user)
        latest = latest_ng = None
        if session:
            events = session.inferenceevent_set.prefetch_related('detections').order_by('-occurred_at')
            latest = events.first()
            latest_ng = events.filter(ai_decision=Decision.NG).first()
        return Response({
            'session': LiveSessionSerializer(session).data if session else None,
            'latest_event': LiveEventSerializer(latest).data if latest else None,
            'latest_ng': LiveEventSerializer(latest_ng).data if latest_ng else None,
            'server_time': utc(timezone.now()),
        })

    # API-19 POST /api/live-sessions/{id}/frames/
    @action(detail=True, methods=['post'])
    def frames(self, request, pk=None):
        request_start = timezone.now()                    # [구간 로그]
        session = self.get_object()
        data = self._valid(FrameSerializer)
        event_id = live_services.submit_frame(session, data['image'], data['captured_at'], request_start)
        return Response({'event_id': event_id, 'session_id': session.id, 'status': 'ACCEPTED',
                         'captured_at': utc(data['captured_at'])}, status=202)

    # API-20 POST /api/live-sessions/{id}/end/
    @action(detail=True, methods=['post'])
    def end(self, request, pk=None):
        s = live_services.end_session(self.get_object())
        return Response({'session_id': s.id, 'status': s.status, 'started_at': utc(s.started_at),
                         'ended_at': utc(s.ended_at),
                         'runtime_sec': int((s.ended_at - s.started_at).total_seconds())})

    # API-21 PATCH /api/live-sessions/{id}/camera-status/
    @action(detail=True, methods=['patch'], url_path='camera-status')
    def camera_status(self, request, pk=None):
        session = self.get_object()
        s = live_services.change_camera_status(session, self._valid(CameraStatusSerializer)['camera_status'])
        return Response({'session_id': s.id, 'camera_status': s.camera_status, 'status': s.status})
