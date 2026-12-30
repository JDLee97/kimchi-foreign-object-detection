"""
[16-03 STEP 6] 버튼으로 카메라 촬영 → 검사

  화면 버튼 → POST /api/camera/requests/        촬영 요청 등록 (작업자 로그인)
  Windows   → POST /api/camera/claim/           1초마다 확인. 요청이 없으면 204
  Windows   → POST /api/camera/{id}/            촬영한 JPEG 전송 → 기존 검사 접수(submit_inspection)
  화면      → GET  /api/camera/requests/{id}/   job_id가 생기면 기존 결과 조회(API-09)로 넘어감

- 촬영 요청은 잠깐만 필요해서 DB가 아니라 Redis에 두고 시간이 지나면 자동 삭제 (migration 없음)
- Windows 프로그램은 X-Camera-Key 헤더로 확인 (환경 변수 CAMERA_KEY, 비어 있으면 모두 거부)
"""
from uuid import uuid4

import redis
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils.crypto import constant_time_compare
from redis.exceptions import RedisError
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsActiveAccount, IsOperator

from . import services
from .metrics import HTTP_COUNT, INSPECT_PATH
from .views import error_response

QUEUE = 'camera:queue'
ALIVE = 'camera:alive'
ALIVE_SECONDS = 15       # 이 시간 동안 확인이 없으면 Windows 프로그램이 꺼진 것으로 봄
WAIT_SECONDS = 20        # 늦게 켜진 프로그램이 오래된 요청을 찍지 않게 함
KEEP_SECONDS = 300


def store():
    return redis.Redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True,
                                socket_timeout=3, socket_connect_timeout=3)


def _key(rid):
    return f'camera:request:{rid}'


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
        r.hset(_key(rid), mapping={'user_id': request.user.id, 'state': 'WAITING'})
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
                         'message': data.get('message'), 'job_id': data.get('job_id')})


# ------------------------------------------------------- Windows 프로그램이 부르는 API
class CameraClaimView(CameraView):
    authentication_classes = []
    permission_classes = [CameraKeyPermission]

    def post(self, request):
        r = store()
        r.set(ALIVE, 1, ex=ALIVE_SECONDS)
        while rid := r.lpop(QUEUE):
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
