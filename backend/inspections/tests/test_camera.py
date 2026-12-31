"""
[16-03 STEP 6] 버튼으로 카메라 촬영 → 검사 (camera.py)
Redis 없이 시험: camera.store를 메모리 저장소로 바꿈
"""
from unittest.mock import patch

from django.test import override_settings
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient, APITestCase

from config.celery import app as celery_app
from inspections import camera
from inspections.models import InferenceEvent, InspectionJob, LiveSession

from .fake_ai import patch_ai
from .helpers import TMP_MEDIA, img, operator

REQ = '/api/camera/requests/'
CLAIM = '/api/camera/claim/'
KEY = {'HTTP_X_CAMERA_KEY': 'cam-key'}


class MemoryRedis:
    """camera.py가 쓰는 명령만 흉내 낸 저장소"""
    def __init__(self):
        self.d = {}

    def exists(self, k): return k in self.d
    def get(self, k): return self.d.get(k)

    def set(self, k, v, ex=None, nx=False):
        if nx and k in self.d:
            return None
        self.d[k] = v
        return True

    def expire(self, k, s): return k in self.d
    def rpush(self, k, v): self.d.setdefault(k, []).append(v)
    def lpop(self, k): return self.d[k].pop(0) if self.d.get(k) else None
    def hgetall(self, k): return dict(self.d.get(k, {}))

    def hset(self, k, field=None, value=None, mapping=None):
        items = mapping or {field: value}
        self.d.setdefault(k, {}).update({a: str(b) for a, b in items.items()})


@override_settings(MEDIA_ROOT=TMP_MEDIA, INSPECTION_ASYNC=False, CAMERA_KEY='cam-key')
class CameraInspectionTest(APITestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.user = operator()
        self.client.force_authenticate(self.user)
        self.win = APIClient()                      # Windows 프로그램 (로그인 없이 키만 사용)
        self.redis = MemoryRedis()
        for p in (patch_ai(), patch.object(camera, 'store', return_value=self.redis)):
            p.start()
            self.addCleanup(p.stop)

    def ask(self):
        self.win.post(CLAIM, **KEY)                 # 프로그램이 켜져 있음을 알림
        return self.client.post(REQ).data['request_id']

    def upload(self, rid, source='usb', body=None):
        body = img().read() if body is None else body
        return self.win.generic('POST', f'/api/camera/{rid}/', body, content_type='image/jpeg',
                                HTTP_X_SOURCE=source, **KEY)

    def test_button_to_result(self):
        rid = self.ask()
        self.assertEqual(self.client.get(f'{REQ}{rid}/').data['state'], 'WAITING')
        self.assertEqual(self.win.post(CLAIM, **KEY).data, {'job_id': rid})
        self.assertEqual(self.win.post(CLAIM, **KEY).status_code, 204)      # 한 요청은 한 번만 촬영
        self.assertEqual(self.upload(rid).status_code, 201)
        s = self.client.get(f'{REQ}{rid}/').data
        job = InspectionJob.objects.get(pk=s['job_id'])
        self.assertEqual((s['state'], job.status, job.user, job.request_id),
                         ('DONE', 'SUCCESS', self.user, rid))
        self.assertEqual(self.upload(rid).status_code, 200)                 # 재전송해도 검사 1건
        self.assertEqual(InspectionJob.objects.count(), 1)

    def test_button_enabled_without_photo(self):
        html = self.client.get('/inspect/photo/').content.decode()
        self.assertRegex(html, r'<button id="analyze-btn"[^>]*>')
        self.assertNotRegex(html, r'<button id="analyze-btn"[^>]*disabled')   # 사진 없이 눌러야 카메라 검사가 시작됨

    def test_program_off(self):
        r = self.client.post(REQ)
        self.assertEqual((r.status_code, r.data['error_code']), (503, 'CAMERA_OFFLINE'))

    def test_wrong_or_empty_key(self):
        self.assertEqual(self.win.post(CLAIM).status_code, 403)
        self.assertEqual(self.win.post(CLAIM, HTTP_X_CAMERA_KEY='x').status_code, 403)
        with override_settings(CAMERA_KEY=''):
            self.assertEqual(self.win.post(CLAIM, HTTP_X_CAMERA_KEY='').status_code, 403)

    def test_capture_failed(self):
        rid = self.ask()
        self.win.post(CLAIM, **KEY)
        self.assertEqual(self.upload(rid, 'error', b'').status_code, 200)
        self.assertEqual(self.client.get(f'{REQ}{rid}/').data['state'], 'FAILED')
        self.assertEqual(InspectionJob.objects.count(), 0)

    def test_broken_photo(self):
        rid = self.ask()
        self.win.post(CLAIM, **KEY)
        self.assertEqual(self.upload(rid, body=b'not a photo').status_code, 400)
        self.assertEqual(self.client.get(f'{REQ}{rid}/').data['state'], 'FAILED')

    def test_other_user_and_login(self):
        rid = self.ask()
        self.client.force_authenticate(operator('worker02'))
        self.assertEqual(self.client.get(f'{REQ}{rid}/').status_code, 404)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post(REQ).status_code, 401)

    def test_expired_request_is_skipped(self):
        rid = self.ask()
        del self.redis.d[camera._key(rid)]
        self.assertEqual(self.win.post(CLAIM, **KEY).status_code, 204)

    def test_redis_down(self):
        with patch.object(camera, 'store', side_effect=RedisConnectionError()):
            r = self.client.post(REQ)
        self.assertEqual((r.status_code, r.data['error_code']), (503, 'QUEUE_UNAVAILABLE'))


READY = {'HTTP_X_CAMERA_STATE': 'ready', 'HTTP_X_CAMERA_MODEL': 'ME2S-2440-16U3C', **KEY}


class LiveCameraTest(CameraInspectionTest):
    """실시간 검사에서 USB 카메라로 촬영 (FR-O-07, FR-O-08). 사진 검사 시험도 그대로 다시 실행됨"""
    fixtures = ['ai_model_initial', 'device_initial']

    def setUp(self):
        super().setUp()
        celery_app.conf.task_always_eager = True
        self.addCleanup(setattr, celery_app.conf, 'task_always_eager', False)

    def status(self):
        return self.client.get('/api/camera/status/').data

    def start(self):
        return self.client.post('/api/live-sessions/', {'device_id': 1}, format='json').data['session_id']

    def shoot(self, sid):
        return self.client.post(REQ, {'session_id': sid}, format='json')

    def test_status(self):
        self.assertEqual(self.status(), {'state': 'OFFLINE', 'name': None})
        self.win.post(CLAIM, **KEY)
        self.assertEqual(self.status()['state'], 'OLD_PROGRAM')
        self.win.post(CLAIM, **READY)
        self.assertEqual(self.status(), {'state': 'READY', 'name': 'ME2S-2440-16U3C'})
        self.win.post(CLAIM, **{**READY, 'HTTP_X_CAMERA_STATE': 'none', 'HTTP_X_CAMERA_MODEL': '<b>'})
        self.assertEqual(self.status(), {'state': 'NO_CAMERA', 'name': 'b'})

    def test_live_photo_is_saved_as_live(self):
        sid = self.start()
        self.win.post(CLAIM, **READY)
        rid = self.shoot(sid).data['request_id']
        self.assertEqual(self.shoot(sid).data['error_code'], 'CAMERA_BUSY')      # 두 탭에서 요청해도 1장
        self.assertEqual(self.win.post(CLAIM, **READY).data, {'job_id': rid})
        self.assertEqual(self.upload(rid).status_code, 202)
        event = InferenceEvent.objects.get()
        self.assertEqual((event.source_mode, event.session_id, InspectionJob.objects.count()), ('LIVE', sid, 0))
        self.assertEqual(self.client.get(f'{REQ}{rid}/').data['event_id'], str(event.pk))
        url = f'/api/camera/photos/{event.pk}/'
        r = self.client.get(url)
        self.assertEqual((r.status_code, r['Content-Type'], r.content), (200, 'image/jpeg', img().read()))
        self.client.force_authenticate(operator('worker02'))
        self.assertEqual(self.client.get(url).status_code, 404)

    def test_end_cancels_waiting_request(self):
        sid = self.start()
        self.win.post(CLAIM, **READY)
        self.shoot(sid)
        self.client.post(f'/api/live-sessions/{sid}/end/')
        self.assertEqual(self.win.post(CLAIM, **READY).status_code, 204)         # 촬영하지 않음
        self.assertEqual(self.shoot(sid).data['error_code'], 'SESSION_NOT_RUNNING')

    def test_photo_after_end_is_not_saved(self):
        sid = self.start()
        self.win.post(CLAIM, **READY)
        rid = self.shoot(sid).data['request_id']
        self.win.post(CLAIM, **READY)
        self.client.post(f'/api/live-sessions/{sid}/end/')
        self.assertEqual(self.upload(rid).status_code, 200)
        self.assertEqual((InferenceEvent.objects.count(), InspectionJob.objects.count()), (0, 0))

    def test_live_request_rejected(self):
        sid = self.start()
        self.win.post(CLAIM, **{**READY, 'HTTP_X_CAMERA_STATE': 'saved'})
        self.assertEqual(self.shoot(sid).data['error_code'], 'CAMERA_NOT_READY')
        self.win.post(CLAIM, **READY)
        self.assertEqual(self.shoot('x').status_code, 409)
        self.client.force_authenticate(operator('worker02'))
        self.assertEqual(self.shoot(sid).status_code, 409)                       # 남의 세션
        self.assertEqual(LiveSession.objects.count(), 1)
