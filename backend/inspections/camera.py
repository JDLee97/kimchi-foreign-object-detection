"""
[16-03 STEP 6] 버튼으로 카메라 촬영 → 검사

  화면 버튼 → POST /api/camera/requests/        촬영 요청 등록 (작업자 로그인)
  Windows   → POST /api/camera/claim/           1초마다 확인. 요청이 없으면 204
  Windows   → POST /api/camera/{id}/            촬영한 JPEG 전송 → 기존 검사 접수(submit_inspection)
  화면      → GET  /api/camera/requests/{id}/   job_id가 생기면 기존 결과 조회(API-09)로 넘어감

실시간 검사(S04)에서 USB 카메라를 쓸 때 (FR-O-07, FR-O-08)
  화면      → GET  /api/camera/status/          연결된 카메라 이름과 상태
  화면      → POST /api/camera/requests/        session_id를 넣으면 사진이 실시간 프레임(API-19)으로 접수됨
  화면      → GET  /api/camera/photos/{event_id}/  방금 판정한 사진 (잠깐만 보관)

- 촬영 요청은 잠깐만 필요해서 DB가 아니라 Redis에 두고 시간이 지나면 자동 삭제 (migration 없음)
- Windows 프로그램은 X-Camera-Key 헤더로 확인 (환경 변수 CAMERA_KEY, 비어 있으면 모두 거부)
"""
import json
import re
from uuid import uuid4

import redis
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from redis.exceptions import RedisError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsActiveAccount, IsOperator

from . import live_services, services
from .metrics import HTTP_COUNT, INSPECT_PATH
from .models import InferenceEvent, LiveSession, SessionStatus
from .views import error_response

QUEUE = 'camera:queue'
ALIVE = 'camera:alive'
INFO = 'camera:info'      # 카메라 프로그램이 알려 준 모델명·상태
ALIVE_SECONDS = 15       # 이 시간 동안 확인이 없으면 Windows 프로그램이 꺼진 것으로 봄
WAIT_SECONDS = 20        # 늦게 켜진 프로그램이 오래된 요청을 찍지 않게 함
KEEP_SECONDS = 300
PHOTO_SECONDS = 120      # 실시간 화면에 보여 줄 사진 보관 시간
STATES = {'ready': 'READY', 'none': 'NO_CAMERA', 'saved': 'SAVED_MODE'}


def store(raw=False):
    """raw=True: 사진처럼 글자가 아닌 값을 읽고 쓸 때"""
    return redis.Redis.from_url(settings.CELERY_BROKER_URL, decode_responses=not raw,
                                socket_timeout=3, socket_connect_timeout=3)


def _key(rid):
    return f'camera:request:{rid}'


def _photo_key(event_id):
    return f'camera:photo:{event_id}'


def camera_status(r):
    """OFFLINE 프로그램 꺼짐 / OLD_PROGRAM 상태를 안 보내는 이전 버전 / NO_CAMERA USB 빠짐 / SAVED_MODE / READY"""
    if not r.exists(ALIVE):
        return {'state': 'OFFLINE', 'name': None}
    info = json.loads(r.get(INFO) or '{}')
    return {'state': info.get('state', 'OLD_PROGRAM'), 'name': info.get('name') or None}


def _running_session(session_id):
    return LiveSession.objects.select_related('ai_model').filter(pk=session_id, status=SessionStatus.RUNNING).first()


def _error(http, code, message):
    return Response({'error_code': code, 'message': message}, status=http)


class CameraKeyPermission(BasePermission):
    message = '카메라 인증 키가 올바르지 않습니다'
    code = 'CAMERA_KEY_INVALID'

    def has_permission(self, request, view):
        expected = settings.CAMERA_KEY
        given = request.headers.get('X-Camera-Key', '')
        return bool(expected) and constant_time_compare(given, expected)


class CameraView(APIView):
    """Redis에 연결할 수 없으면 503"""

    def handle_exception(self, exc):
        if isinstance(exc, RedisError):
            return _error(503, 'QUEUE_UNAVAILABLE', '작업 대기열에 연결할 수 없습니다')
        return super().handle_exception(exc)


# ------------------------------------------------------------ 화면이 부르는 API
class CameraRequestView(CameraView):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]

    def post(self, request):
        r = store()
        if not r.exists(ALIVE):
            return _error(503, 'CAMERA_OFFLINE', '카메라 프로그램이 꺼져 있습니다 (win_camera_auto.py)')
        rid = str(uuid4())
        fields = {'user_id': request.user.id, 'state': 'WAITING'}
        session_id = request.data.get('session_id')
        if session_id is not None:                              # 실시간 검사
            session = _running_session(session_id) if str(session_id).isdecimal() else None
            if session is None or session.user_id != request.user.id:
                return _error(409, 'SESSION_NOT_RUNNING', '진행 중인 검사가 없습니다')
            if camera_status(r)['state'] != 'READY':
                return _error(503, 'CAMERA_NOT_READY', '카메라가 연결되어 있지 않습니다')
            # 두 탭에서 열어도 간격마다 1장만 찍음
            if not r.set(f'camera:live:{session.pk}', rid, nx=True, ex=max(1, settings.LIVE_CAMERA_INTERVAL_SECONDS - 2)):
                return _error(409, 'CAMERA_BUSY', '이미 촬영 중입니다')
            fields['session_id'] = session.pk
        r.hset(_key(rid), mapping=fields)
        r.expire(_key(rid), WAIT_SECONDS)
        r.rpush(QUEUE, rid)
        r.expire(QUEUE, KEEP_SECONDS)
        return Response({'request_id': rid, 'state': 'WAITING'}, status=202)


class CameraRequestDetailView(CameraView):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]

    def get(self, request, rid):
        data = store().hgetall(_key(rid))
        if data.get('user_id') != str(request.user.id):        # 만료됐거나 남의 요청
            return _error(404, 'NOT_FOUND', '카메라가 제때 응답하지 않았습니다. 다시 눌러 주세요')
        return Response({'request_id': str(rid), 'state': data['state'],
                         'message': data.get('message'), 'job_id': data.get('job_id'),
                         'event_id': data.get('event_id')})


class CameraStatusView(CameraView):
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]

    def get(self, request):
        return Response(camera_status(store()))


class CameraLivePhotoView(CameraView):
    """실시간 검사 사진. OK 프레임은 추론 뒤 서버에서 지워지므로 화면용으로 잠깐 보관한 것"""
    permission_classes = [IsAuthenticated, IsActiveAccount, IsOperator]

    def get(self, request, event_id):
        mine = InferenceEvent.objects.filter(pk=event_id, session__user=request.user).exists()
        photo = store(raw=True).get(_photo_key(event_id)) if mine else None
        if photo is None:
            return _error(404, 'NOT_FOUND', '사진이 없습니다')
        return HttpResponse(photo, content_type='image/jpeg', headers={'Cache-Control': 'no-store'})


# ------------------------------------------------------- Windows 프로그램이 부르는 API
class CameraClaimView(CameraView):
    authentication_classes = []
    permission_classes = [CameraKeyPermission]

    def post(self, request):
        r = store()
        r.set(ALIVE, 1, ex=ALIVE_SECONDS)
        state = STATES.get(request.headers.get('X-Camera-State'))
        if state:                                              # 이전 버전 프로그램은 보내지 않음
            name = re.sub(r'[^A-Za-z0-9 ._-]', '', request.headers.get('X-Camera-Model', ''))[:50]
            r.set(INFO, json.dumps({'state': state, 'name': name}), ex=ALIVE_SECONDS)
        while rid := r.lpop(QUEUE):
            session_id = r.hgetall(_key(rid)).get('session_id')
            if session_id and not _running_session(session_id):
                continue                                       # [종료]를 누른 뒤에는 찍지 않음
            if r.expire(_key(rid), KEEP_SECONDS):              # 기다리다 만료된 요청은 건너뜀
                r.hset(_key(rid), 'state', 'TAKING')
                return Response({'job_id': rid})
        return Response(status=204)


class CameraPhotoView(CameraView):
    authentication_classes = []
    permission_classes = [CameraKeyPermission]

    def post(self, request, rid):
        r = store()
        r.set(ALIVE, 1, ex=ALIVE_SECONDS)
        data = r.hgetall(_key(rid))
        if data.get('state') == 'DONE':                        # 같은 사진 재전송
            return Response({'job_id': data['job_id']})
        if data.get('state') != 'TAKING':
            return _error(404, 'NOT_FOUND', '촬영 요청이 없거나 만료되었습니다')

        source = request.headers.get('X-Source')
        if source != 'usb':
            message = ('카메라가 사진을 찍지 못했습니다. USB 연결과 GalaxyView 종료를 확인하세요'
                       if source == 'error' else '실제 카메라 사진이 아닙니다')
            r.hset(_key(rid), mapping={'state': 'FAILED', 'message': message})
            return Response({'job_id': None})
        if data.get('session_id'):
            return self.live_frame(r, rid, data['session_id'], request)

        user = get_user_model().objects.get(pk=data['user_id'])
        photo = SimpleUploadedFile('camera.jpg', request.body, content_type='image/jpeg')
        try:
            code, job = services.submit_inspection(user, photo, str(rid))
        except services.ServiceError as e:
            result = {'state': 'FAILED', 'message': e.message}
            if e.job:                                          # 검사가 만들어진 뒤 실패 → 화면에서 재검사 가능
                result = {'state': 'DONE', 'job_id': str(e.job.id)}
            r.hset(_key(rid), mapping=result)
            return error_response(e)
        r.hset(_key(rid), mapping={'state': 'DONE', 'job_id': str(job.id)})
        HTTP_COUNT.labels(INSPECT_PATH, 'POST', str(code)).inc()   # L01: 카메라 검사도 접수 건수에 포함
        return Response({'job_id': str(job.id)}, status=code)

    def live_frame(self, r, rid, session_id, request):
        """실시간 검사: 사진 검사로 저장하지 않고 진행 중인 세션의 프레임으로 접수 (API-19와 같은 처리)"""
        now = timezone.now()
        session = _running_session(session_id)
        try:
            if session is None:                                # 찍는 사이 [종료] → 저장하지 않음
                raise services.ServiceError(409, 'SESSION_NOT_RUNNING', '종료된 검사입니다')
            photo = SimpleUploadedFile('camera.jpg', request.body, content_type='image/jpeg')
            event_id = live_services.submit_frame(session, photo, now, now)
        except services.ServiceError as e:
            r.hset(_key(rid), mapping={'state': 'FAILED', 'message': e.message})
            return Response({'job_id': None})
        store(raw=True).set(_photo_key(event_id), request.body, ex=PHOTO_SECONDS)
        r.hset(_key(rid), mapping={'state': 'DONE', 'job_id': event_id, 'event_id': event_id})
        return Response({'job_id': event_id}, status=202)
