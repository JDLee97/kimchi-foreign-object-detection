"""
[1단계 · 테이블] device, live_session, inference_event(사진·실시간) DB 제약
근거: 03 테이블명세서 T03·T05·T07, 4.2·4.3절, DR-01·05·06
DB가 직접 거절하는지 보려고 full_clean 없이 바로 저장한다.
"""
from datetime import timedelta

from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone

from inspections.models import AiModel, Device, InferenceEvent, InspectionJob, LiveSession

from .helpers import operator


class LiveTableTest(TestCase):
    fixtures = ['ai_model_initial', 'device_initial']

    def setUp(self):
        self.model = AiModel.objects.get(pk=1)
        self.device = Device.objects.get(camera_ref='CAM-01')
        self.user = operator()

    def assertRejected(self, constraint, fn):
        """다른 제약 때문에 우연히 막힌 것이 아닌지 제약(또는 컬럼) 이름까지 확인"""
        with self.assertRaises(IntegrityError) as cm:
            with transaction.atomic():
                fn()
        self.assertIn(constraint, str(cm.exception))

    def session(self, **kw):
        return LiveSession.objects.create(**{'user': self.user, 'device': self.device,
                                             'ai_model': self.model, **kw})

    def job(self):
        return InspectionJob.objects.create(request_id='r1', user=self.user, input_ref='a.jpg',
                                            image_hash='h' * 64, ai_model=self.model)

    def event(self, **kw):
        return InferenceEvent.objects.create(**{
            'ai_model': self.model, 'model_version': 'v1', 'rule_version': 'r2', 'ai_decision': 'OK',
            'detection_count': 0, 'image_width': 640, 'image_height': 480, 'inference_ms': 30,
            'occurred_at': timezone.now(), **kw})

    # ---------------------------------------------------------------- device
    def test_initial_device(self):
        self.assertEqual(Device.objects.count(), 1)
        self.assertEqual((self.device.display_ref, self.device.config_status, self.device.last_connected_at),
                         ('1번 라인 카메라', 'READY', None))
        call_command('loaddata', 'device_initial', verbosity=0)       # 두 번 넣어도 1대
        self.assertEqual(Device.objects.count(), 1)

    def test_device_constraints(self):
        self.assertEqual(Device.objects.create(camera_ref='CAM-02', display_ref='2번').config_status, 'NOT_READY')
        self.assertRejected('camera_ref', lambda: Device.objects.create(camera_ref='CAM-01', display_ref='중복'))
        self.assertRejected('device_config_status_valid', lambda: Device.objects.create(
            camera_ref='CAM-03', display_ref='3번', config_status='WRONG'))

    # ---------------------------------------------------------- live_session
    def test_session_defaults(self):
        s = self.session()
        self.assertEqual((s.status, s.camera_status, s.ended_at), ('RUNNING', 'CONNECTED', None))
        self.assertIsNotNone(s.started_at)

    def test_one_running_per_device(self):
        first = self.session()
        self.assertRejected('device', lambda: self.session(user=operator('worker02')))
        other = Device.objects.create(camera_ref='CAM-02', display_ref='2번')
        self.session(device=other, user=operator('worker03'))         # 다른 카메라는 가능
        LiveSession.objects.filter(pk=first.pk).update(status='ENDED', ended_at=timezone.now())
        second = self.session()                                       # 끝난 뒤에는 다시 시작 가능
        LiveSession.objects.filter(pk=second.pk).update(status='ENDED', ended_at=timezone.now())
        self.assertEqual(LiveSession.objects.filter(device=self.device, status='ENDED').count(), 2)

    def test_session_status_values(self):
        qs = LiveSession.objects.filter(pk=self.session().pk)
        for bad in ('PAUSED', 'STOPPED'):
            self.assertRejected('session_status_valid',
                                lambda: qs.update(status=bad, ended_at=timezone.now()))
        self.assertRejected('session_camera_status_valid', lambda: qs.update(camera_status='WRONG'))
        self.assertEqual(qs.update(camera_status='DISCONNECTED'), 1)  # 끊겨도 RUNNING 유지
        self.assertEqual(qs.get().status, 'RUNNING')

    def test_session_ended_at(self):
        s = self.session()
        qs = LiveSession.objects.filter(pk=s.pk)
        self.assertRejected('session_done_has_ended_at', lambda: qs.update(status='ENDED'))
        self.assertRejected('session_ended_after_started', lambda: qs.update(
            status='ENDED', ended_at=s.started_at - timedelta(seconds=1)))
        self.assertEqual(qs.update(status='ENDED', ended_at=s.started_at), 1)   # 같은 시각은 허용

    # ------------------------------------------------------- inference_event
    def test_live_events(self):
        s = self.session()
        self.event(session=s, source_mode='LIVE')
        ng = self.event(session=s, source_mode='LIVE', ai_decision='NG', result_ref='live/ng.jpg')
        self.assertEqual((ng.job_id, ng.input_ref, ng.image_hash), (None, None, None))
        self.assertEqual(InferenceEvent.objects.filter(session=s).count(), 2)   # 세션 1개에 여러 건
        s.refresh_from_db()
        self.assertEqual((s.status, s.ended_at), ('RUNNING', None))             # NG여도 RUNNING

    def test_event_job_or_session(self):
        s, j = self.session(), self.job()
        self.assertRejected('event_job_or_session', lambda: self.event())
        self.assertRejected('event_job_or_session', lambda: self.event(job=j, session=s))
        self.event(job=j, input_ref=j.input_ref, image_hash=j.image_hash)       # 사진 검사

    def test_event_source_mode(self):
        s = self.session()
        self.assertRejected('event_source_mode_valid', lambda: self.event(session=s, source_mode='VIDEO'))

    def test_protect(self):
        s = self.session()
        self.event(session=s, source_mode='LIVE')
        for obj in (s, self.device, self.user):
            with self.assertRaises(ProtectedError):
                obj.delete()
