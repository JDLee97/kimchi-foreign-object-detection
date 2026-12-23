"""
실시간 검사 API-16~21 (06 5.2절 A16~A21, ASYNC-04)
- 워커 없이 시험: CELERY_TASK_ALWAYS_EAGER=True → delay()가 바로 실행됨
"""
import shutil
import tempfile
import threading
from datetime import datetime, timedelta, timezone as dt_tz
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.db import close_old_connections, connection
from django.test import TransactionTestCase, override_settings
from django.utils import timezone
from kombu.exceptions import OperationalError
from prometheus_client import REGISTRY
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient, APITestCase

from accounts.models import User
from config.celery import app as celery_app
from inspections import live_services
from inspections.models import AiModel, DetectionResult, Device, InferenceEvent, InspectionJob, LiveSession
from inspections.tasks import run_live_frame

from . import fake_ai
from .fake_ai import patch_ai
from .helpers import img, operator

URL = '/api/live-sessions/'
CAPTURED = '2026-12-22T01:10:05Z'


class LiveApiTest(APITestCase):
    fixtures = ['ai_model_initial', 'device_initial']

    def setUp(self):
        self.media = Path(tempfile.mkdtemp(prefix='live_media_'))
        self.addCleanup(shutil.rmtree, self.media, True)
        media = override_settings(MEDIA_ROOT=self.media)
        media.enable()
        self.addCleanup(media.disable)
        self.user = operator()
        self.client.force_authenticate(self.user)
        self.other = APIClient()
        self.other.force_authenticate(operator('worker02'))
        p = patch_ai()
        p.start()
        self.addCleanup(p.stop)
        celery_app.conf.task_always_eager = True
        self.addCleanup(setattr, celery_app.conf, 'task_always_eager', False)

    def start(self, client=None, device_id=1):
        return (client or self.client).post(URL, {'device_id': device_id}, format='json')

    def frame(self, sid, scenario='ok', client=None, captured_at=CAPTURED, **kw):
        fake_ai.use(scenario)
        return (client or self.client).post(f'{URL}{sid}/frames/', {
            'image': img('frame.jpg', **kw), 'captured_at': captured_at}, format='multipart')

    def current(self, client=None):
        return (client or self.client).get(f'{URL}current/').data

    def files(self):
        return sorted(str(p.relative_to(self.media)) for p in self.media.rglob('*') if p.is_file())

    def assertError(self, r, status, code):
        self.assertEqual((r.status_code, r.data['error_code']), (status, code))

    # ------------------------------------------------------------ API-16
    def test_A16_200_devices(self):
        r = self.client.get('/api/devices/')
        self.assertEqual((r.status_code, r.data), (200, {'results': [{
            'id': 1, 'camera_ref': 'CAM-01', 'display_ref': '1번 라인 카메라', 'config_status': 'READY',
            'last_connected_at': None, 'in_use': False}]}))
        self.start()
        d = self.other.get('/api/devices/').data['results'][0]
        self.assertTrue(d['in_use'])
        self.assertRegex(d['last_connected_at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_A16_401_and_admin(self):
        self.assertError(APIClient().get('/api/devices/'), 401, 'TOKEN_INVALID')
        admin = APIClient()
        admin.force_authenticate(User.objects.create(username='boss', name='관리자', email='b@example.com',
                                                     role='ADMIN', account_status='ACTIVE', is_active=True))
        self.assertEqual(admin.get('/api/devices/').status_code, 200)
        self.assertError(self.start(admin), 403, 'PERMISSION_DENIED')                    # A17-403
        self.assertError(admin.get(f'{URL}current/'), 403, 'PERMISSION_DENIED')

    # ------------------------------------------------------------ API-17
    def test_A17_201_start(self):
        r = self.start()
        self.assertEqual(r.status_code, 201)
        s = LiveSession.objects.get()
        self.assertEqual({k: r.data[k] for k in ('session_id', 'device_id', 'ai_model', 'status',
                                                 'camera_status', 'ended_at')},
                         {'session_id': s.id, 'device_id': 1, 'ai_model': {'id': 1, 'model_version': 'v1'},
                          'status': 'RUNNING', 'camera_status': 'CONNECTED', 'ended_at': None})
        self.assertEqual((s.user, s.device.last_connected_at), (self.user, s.started_at))

    def test_A17_409_one_per_device_and_user(self):
        Device.objects.create(camera_ref='CAM-02', display_ref='2번')
        two = Device.objects.get(camera_ref='CAM-02').id
        self.start()
        self.assertError(self.start(), 409, 'SESSION_RUNNING')                           # 같은 요청 다시
        self.assertError(self.start(device_id=two), 409, 'SESSION_RUNNING')              # 작업자당 1개
        self.assertError(self.start(self.other), 409, 'SESSION_RUNNING')                 # 카메라당 1개
        self.assertEqual(self.start(self.other, two).status_code, 201)
        self.assertEqual(LiveSession.objects.count(), 2)

    def test_A17_400(self):
        for body in ({}, {'device_id': 9999}, {'device_id': 'abc'}):
            self.assertError(self.client.post(URL, body, format='json'), 400, 'VALIDATION_ERROR')

    def test_A17_503_no_model(self):
        AiModel.objects.update(is_active=False)
        self.assertError(self.start(), 503, 'NO_ACTIVE_MODEL')
        self.assertEqual(LiveSession.objects.count(), 0)

    def age(self, sid, seconds):
        at = timezone.now() - timedelta(seconds=seconds)
        LiveSession.objects.filter(pk=sid).update(started_at=at)
        return at

    def test_stale_session_ended_on_start(self):
        # 결과가 있으면 마지막 결과 시각에 종료
        sid = self.start().data['session_id']
        self.frame(sid)
        self.age(sid, 600)
        last = timezone.now() - timedelta(seconds=130)
        InferenceEvent.objects.update(recorded_at=last)
        second = self.start(self.other)                       # 다른 작업자가 같은 카메라로 시작
        self.assertEqual(second.status_code, 201)
        s = LiveSession.objects.get(pk=sid)
        self.assertEqual((s.status, s.ended_at), ('ENDED', last))
        # 결과가 없으면 시작 시각에 종료
        at = self.age(second.data['session_id'], 130)
        self.assertEqual(self.start().status_code, 201)
        s = LiveSession.objects.get(pk=second.data['session_id'])
        self.assertEqual((s.status, s.ended_at), ('ENDED', at))

    def test_not_stale(self):
        sid = self.start().data['session_id']
        self.age(sid, 110)                                    # 2분 전
        self.assertError(self.start(), 409, 'SESSION_RUNNING')
        self.age(sid, 600)
        self.frame(sid)                                       # 오래됐어도 방금 결과가 있으면 진행 중
        self.assertError(self.start(), 409, 'SESSION_RUNNING')

    # ------------------------------------------------------------ API-18
    def test_A18_200_current(self):
        self.assertEqual({k: v for k, v in self.current().items() if k != 'server_time'},
                         {'session': None, 'latest_event': None, 'latest_ng': None})
        sid = self.start().data['session_id']
        d = self.current()
        self.assertEqual((d['session']['session_id'], d['session']['status'], d['latest_event']),
                         (sid, 'RUNNING', None))
        self.assertIsNone(self.current(self.other)['session'])            # 본인 것만
        self.client.post(f'{URL}{sid}/end/')
        self.assertEqual(self.current()['session']['status'], 'ENDED')    # 없으면 최근에 끝난 세션
        new = self.start().data['session_id']
        self.assertEqual(self.current()['session']['session_id'], new)

    def test_A18_order_by_captured_at(self):
        # 늦게 처리돼도 촬영 시각이 최신인 결과가 latest_event
        sid = self.start().data['session_id']
        new = self.frame(sid, captured_at='2026-12-22T01:10:10Z').data['event_id']
        self.frame(sid, captured_at='2026-12-22T01:10:05Z')
        self.assertEqual(self.current()['latest_event']['event_id'], new)

    # ------------------------------------------------------------ API-19
    def test_A19_202_ok_frame(self):
        sid = self.start().data['session_id']
        with patch.object(run_live_frame, 'delay', wraps=run_live_frame.delay) as delay:
            r = self.frame(sid)
        delay.assert_called_once()
        self.assertEqual((r.status_code, r.data), (202, {
            'event_id': r.data['event_id'], 'session_id': sid, 'status': 'ACCEPTED', 'captured_at': CAPTURED}))
        e = InferenceEvent.objects.get()
        self.assertEqual((str(e.id), e.source_mode, e.session_id, e.job_id, e.ai_decision, e.result_ref),
                         (r.data['event_id'], 'LIVE', sid, None, 'OK', None))
        self.assertEqual((e.input_ref, e.image_hash, e.model_version, e.rule_version), (None, None, 'v1', 'r2'))
        self.assertEqual(e.occurred_at, datetime(2026, 12, 22, 1, 10, 5, tzinfo=dt_tz.utc))
        self.assertEqual(InspectionJob.objects.count(), 0)
        self.assertEqual(self.files(), [])                                # OK는 사진을 남기지 않음
        latest = self.current()['latest_event']                           # A18-200-2
        self.assertEqual((latest['event_id'], latest['occurred_at'], latest['detections']),
                         (r.data['event_id'], CAPTURED, []))

    def test_A19_NG_evidence_and_running(self):
        sid = self.start().data['session_id']
        ng = self.frame(sid, 'ng', captured_at='2026-12-22T01:10:05Z').data['event_id']
        self.frame(sid, 'unknown', captured_at='2026-12-22T01:10:10Z')
        d = self.current()
        ref = f'live/{sid}/{ng}.jpg'
        self.assertEqual(self.files(), [ref])                             # NG만 보관, 임시 파일 없음
        self.assertEqual((d['latest_ng']['event_id'], d['latest_ng']['result_ref']), (ng, ref))
        self.assertEqual(d['latest_ng']['detections'], [
            {'detection_index': 0, 'class_label': 'insect', 'confidence': 0.8, 'bbox': [64, 48, 256, 240]}])
        self.assertEqual((d['latest_event']['ai_decision'], d['latest_event']['result_ref']), ('UNKNOWN', None))
        self.assertEqual((d['session']['status'], d['session']['ended_at']), ('RUNNING', None))
        self.assertEqual(DetectionResult.objects.count(), 2)

    def test_A19_evidence_save_failed_keeps_result(self):
        sid = self.start().data['session_id']
        with patch.object(Path, 'replace', side_effect=OSError('disk full')):
            self.frame(sid, 'ng')
        e = InferenceEvent.objects.get()
        self.assertEqual((e.ai_decision, e.result_ref, self.files()), ('NG', None, []))

    def test_A19_db_save_failed_leaves_nothing(self):
        sid = self.start().data['session_id']
        with patch.object(DetectionResult.objects, 'bulk_create', side_effect=RuntimeError('db')):
            self.assertEqual(self.frame(sid, 'ng').status_code, 202)
        self.assertEqual((InferenceEvent.objects.count(), self.files()), (0, []))

    def test_A19_202_2_ai_failures_not_saved(self):
        sid = self.start().data['session_id']
        for scenario in ('down', 'slow', 'badbox'):
            self.assertEqual(self.frame(sid, scenario).status_code, 202)
        self.assertEqual((InferenceEvent.objects.count(), self.files()), (0, []))
        self.assertEqual(self.current()['session']['status'], 'RUNNING')
        self.frame(sid)                                                   # 다음 프레임은 정상 처리
        self.assertEqual(InferenceEvent.objects.count(), 1)

    def test_A19_400(self):
        sid = self.start().data['session_id']
        url = f'{URL}{sid}/frames/'
        self.assertError(self.client.post(url, {'image': img()}, format='multipart'), 400, 'VALIDATION_ERROR')
        self.assertError(self.client.post(url, {'captured_at': CAPTURED}, format='multipart'),
                         400, 'VALIDATION_ERROR')
        self.assertError(self.frame(sid, captured_at='어제'), 400, 'VALIDATION_ERROR')
        self.assertError(self.frame(sid, fmt='PNG'), 400, 'INVALID_IMAGE')
        self.assertEqual((InferenceEvent.objects.count(), self.files()), (0, []))

    def test_A19_404(self):
        sid = self.start().data['session_id']
        self.assertError(self.frame(sid, client=self.other), 404, 'NOT_FOUND')
        self.assertError(self.frame(9999), 404, 'NOT_FOUND')
        for url, method in ((f'{URL}{sid}/end/', 'post'), (f'{URL}{sid}/camera-status/', 'patch')):
            self.assertError(getattr(self.other, method)(url, {'camera_status': 'CONNECTED'}, format='json'),
                             404, 'NOT_FOUND')
        self.assertEqual(LiveSession.objects.get().status, 'RUNNING')

    def test_A19_503_queue_down(self):
        sid = self.start().data['session_id']
        for exc in (OperationalError('redis down'), RedisConnectionError('redis down')):
            with patch.object(run_live_frame, 'delay', side_effect=exc):
                self.assertError(self.frame(sid), 503, 'QUEUE_UNAVAILABLE')
        self.assertEqual((InferenceEvent.objects.count(), self.files()), (0, []))
        self.assertEqual(self.frame(sid).status_code, 202)                # 복구 뒤에는 이어서 검사

    # ------------------------------------------------------------ API-20
    def test_A20_end(self):
        sid = self.start().data['session_id']
        self.age(sid, 1800)
        r = self.client.post(f'{URL}{sid}/end/')
        self.assertEqual((r.status_code, r.data['session_id'], r.data['status'], r.data['runtime_sec']),
                         (200, sid, 'ENDED', 1800))
        self.assertIsNotNone(r.data['ended_at'])
        self.assertError(self.client.post(f'{URL}{sid}/end/'), 409, 'SESSION_ALREADY_ENDED')
        self.assertError(self.frame(sid), 409, 'SESSION_NOT_RUNNING')                    # A19-409
        self.assertError(self.client.patch(f'{URL}{sid}/camera-status/', {'camera_status': 'CONNECTED'},
                                           format='json'), 409, 'SESSION_NOT_RUNNING')
        self.assertEqual(self.files(), [])

    # ------------------------------------------------------------ API-21
    def test_A21_camera_status(self):
        sid = self.start().data['session_id']
        old = timezone.now() - timedelta(hours=1)
        Device.objects.update(last_connected_at=old)
        url = f'{URL}{sid}/camera-status/'
        for value, updated in (('DISCONNECTED', False), ('CONNECTED', True)):
            r = self.client.patch(url, {'camera_status': value}, format='json')
            self.assertEqual((r.status_code, r.data),
                             (200, {'session_id': sid, 'camera_status': value, 'status': 'RUNNING'}))
            self.assertEqual(Device.objects.get().last_connected_at > old, updated)      # 연결됐을 때만 갱신
        for body in ({'camera_status': 'WRONG'}, {}):
            self.assertError(self.client.patch(url, body, format='json'), 400, 'VALIDATION_ERROR')

    # ------------------------------------------------------------ S04 화면
    def test_live_page(self):
        for sec, text in ((5, '추론 5초에 1장 (1분 12장)'), (10, '추론 10초에 1장 (1분 6장)')):
            with override_settings(LIVE_FRAME_INTERVAL_SECONDS=sec):
                r = self.client.get('/inspect/live/')
            self.assertContains(r, f'data-interval="{sec}"')
            self.assertContains(r, text)
        for old in ('일시정지', '재개', '강제 종료'):
            self.assertNotContains(r, old)

    # ------------------------------------------------------------ 구간 로그·지표
    def test_live_logs_and_metrics(self):
        def value(name, **labels):
            return REGISTRY.get_sample_value(name, labels) or 0

        def snapshot():
            return [value('kimchi_live_frames_total', result='accepted'),
                    value('kimchi_live_frames_total', result='queue_failed'),
                    value('kimchi_live_frames_finished_total', outcome='success', error_code=''),
                    value('kimchi_live_frames_finished_total', outcome='failure', error_code='AI_TIMEOUT'),
                    value('kimchi_live_frames_finished_total', outcome='failure', error_code='SAVE_FAILED'),
                    value('kimchi_live_stage_duration_seconds_count', stage='end_to_end'),
                    value('kimchi_live_stage_duration_seconds_count', stage='db_save'),
                    value('kimchi_stage_duration_seconds_count', stage='end_to_end')]     # 사진 검사 지표
        sid = self.start().data['session_id']
        before = snapshot()
        with self.assertLogs('inspections', 'INFO') as cm:
            eid = self.frame(sid, 'ng').data['event_id']
            self.frame(sid, 'slow')
            with patch.object(DetectionResult.objects, 'bulk_create', side_effect=RuntimeError('db')):
                self.frame(sid, 'ng')
            with patch.object(run_live_frame, 'delay', side_effect=OperationalError('down')):
                self.frame(sid)
        self.assertEqual([a - b for a, b in zip(snapshot(), before)], [3, 1, 1, 1, 1, 3, 1, 0])
        lines = [r.getMessage() for r in cm.records]
        mine = [m for m in lines if f'job_id={eid} session_id={sid} ' in m]
        self.assertEqual([m.split()[0] for m in mine],
                         ['event=live_frame_accepted', 'event=live_frame_started',
                          'event=live_frame_finished', 'event=live_frame_queued'])   # 바로 실행이라 queued가 마지막
        self.assertRegex(mine[2], r'status=SUCCESS error_code=- decision=NG .*ai_http_ms=\d.* total_ms=\d')
        for code in ('AI_TIMEOUT', 'SAVE_FAILED'):
            self.assertTrue(any(f'status=FAILED error_code={code} decision=-' in m for m in lines), code)
        self.assertTrue(any('event=live_queue_failed' in m for m in lines))


@skipUnless(connection.vendor == 'postgresql', '동시 요청은 PostgreSQL에서만 시험')
class ConcurrentStartTest(TransactionTestCase):
    fixtures = ['ai_model_initial', 'device_initial']

    def race(self, jobs):
        """jobs: [(user, device)] 를 동시에 시작 → 결과 코드 목록"""
        barrier, results = threading.Barrier(len(jobs)), []

        def run(user, device):
            try:
                barrier.wait()
                live_services.start_session(user, device)
                results.append(201)
            except live_services.ServiceError as e:
                results.append(e.http)
            finally:
                close_old_connections()
                connection.close()
        threads = [threading.Thread(target=run, args=j) for j in jobs]
        [t.start() for t in threads]
        [t.join() for t in threads]
        return sorted(results)

    def test_same_user_different_devices(self):
        user = operator()
        devices = [Device.objects.create(camera_ref=f'C{i}', display_ref=f'{i}') for i in range(5)]
        self.assertEqual(self.race([(user, d) for d in devices]), [201, 409, 409, 409, 409])
        self.assertEqual(LiveSession.objects.filter(status='RUNNING').count(), 1)

    def test_same_device_different_users(self):
        device = Device.objects.get(pk=1)
        self.assertEqual(self.race([(operator(f'w{i}'), device) for i in range(5)]), [201, 409, 409, 409, 409])
        self.assertEqual(LiveSession.objects.filter(status='RUNNING').count(), 1)
