"""
[STEP 2 · 4회차] 검사 API + AI 서버(main.py, 모델만 가짜) 검증
06 실행검증 V09~V19, V21, V22, V26, V29 중 API로 확인 가능한 것
"""
from datetime import datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from inspections import services
from inspections.models import AiModel, DetectionResult, Device, InferenceEvent, InspectionJob, LiveSession

from . import fake_ai
from .fake_ai import patch_ai
from .helpers import TMP_MEDIA, img, operator

URL = '/api/inspections/'


@override_settings(MEDIA_ROOT=TMP_MEDIA, INSPECTION_ASYNC=False)   # [비동기] 이 파일은 동기 흐름 시험 (.env 값과 무관)
class InspectionApiTest(APITestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.user = operator()
        self.client.force_authenticate(self.user)
        p = patch_ai()            # requests.post → ai-server/main.py (모델만 가짜)
        p.start()
        self.addCleanup(p.stop)

    def post(self, name='sample.jpg', rid='req-001', **kw):
        fake_ai.use(name)
        return self.client.post(URL, {'image': img(name, **kw), 'request_id': rid}, format='multipart')

    # V09 10MB 넘는 사진 / PDF → 400, Job 없음
    def test_V09_bad_files(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        pdf = SimpleUploadedFile('a.pdf', b'%PDF-1.4 fake', content_type='application/pdf')
        r = self.client.post(URL, {'image': pdf, 'request_id': 'r1'}, format='multipart')
        self.assertEqual((r.status_code, r.data['error_code']), (400, 'INVALID_IMAGE'))
        with mock.patch('inspections.services.MAX_BYTES', 100):
            r = self.post(rid='r2')
        self.assertEqual((r.status_code, r.data['error_code']), (400, 'FILE_TOO_LARGE'))
        self.assertEqual(InspectionJob.objects.count(), 0)

    # V10 정상 사진 → 201 SUCCESS, 결과·BBox
    def test_V10_success(self):
        r = self.post()
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data['status'], 'SUCCESS')
        self.assertEqual(r.data['result']['ai_decision'], 'NG')
        self.assertNotIn('final_decision', r.data['result'])
        e = InferenceEvent.objects.get()                  # 사진 검사는 input_ref·image_hash를 계속 저장
        self.assertEqual((e.source_mode, e.session_id, str(e.job_id)), ('PHOTO', None, r.data['job_id']))
        self.assertEqual((e.input_ref, e.image_hash), (e.job.input_ref, e.job.image_hash))
        self.assertTrue(e.input_ref and e.image_hash)
        self.assertEqual(len(r.data['result']['detections'][0]['bbox']), 4)
        self.assertTrue(r.data['created_at'].endswith('Z'))

    # V11 같은 request_id·같은 사진 → 200 기존 Job / 다른 사진 → 409
    def test_V11_resend(self):
        first = self.post()
        again = self.post()
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.data['job_id'], first.data['job_id'])
        self.assertEqual(InspectionJob.objects.count(), 1)
        other = self.post(color=(0, 0, 255))
        self.assertEqual((other.status_code, other.data['error_code']), (409, 'REQUEST_CONFLICT'))

    # V12 다른 작업자의 job_id로 API-09, API-15 → 404
    def test_V12_other_user_404(self):
        job_id = self.post().data['job_id']
        self.client.force_authenticate(operator('worker02'))
        self.assertEqual(self.client.get(f'{URL}{job_id}/').status_code, 404)
        self.assertEqual(self.client.get(f'{URL}{job_id}/image/').status_code, 404)
        self.client.force_authenticate(self.user)
        self.assertEqual(self.client.get(f'{URL}{job_id}/image/').status_code, 200)

    # V13 이물 없음 → Event 1, Detection 0, OK
    def test_V13_ok(self):
        r = self.post('ok.jpg')
        self.assertEqual(r.data['result']['ai_decision'], 'OK')
        self.assertEqual((InferenceEvent.objects.count(), DetectionResult.objects.count()), (1, 0))

    # V14 Mock NG(0.8) / UNKNOWN(0.3)
    def test_V14_ng_unknown(self):
        self.assertEqual(self.post('ng.jpg', 'a').data['result']['reasons'], ['FOREIGN_OBJECT'])
        u = self.post('unknown.jpg', 'b').data['result']
        self.assertEqual((u['ai_decision'], u['reasons']), ('UNKNOWN', ['LOW_CONFIDENCE']))
        v = self.post('invalid.jpg', 'c').data['result']
        self.assertEqual((v['ai_decision'], v['reasons']), ('UNKNOWN', ['INPUT_INVALID']))

    # V15 결과 저장 중 오류 → FAILED·SAVE_FAILED, Event 0, 500
    def test_V15_save_failed(self):
        self.client.raise_request_exception = False
        with mock.patch('inspections.services.DetectionResult.objects.bulk_create',
                        side_effect=RuntimeError('boom')):
            r = self.post()
        self.assertEqual(r.status_code, 500)
        job = InspectionJob.objects.get()
        self.assertEqual((job.status, job.error_code), ('FAILED', 'SAVE_FAILED'))
        self.assertEqual(InferenceEvent.objects.count(), 0)
        # 05 화면설계: 같은 request_id로 다시 보내면 기존 Job(FAILED)을 200으로 받음
        again = self.post()
        self.assertEqual((again.status_code, again.data['status']), (200, 'FAILED'))

    # V16 AI 끈 상태 → 503 + job_id, Job FAILED·AI_UNAVAILABLE
    def test_V16_ai_down(self):
        r = self.post('down.jpg')
        self.assertEqual((r.status_code, r.data['error_code']), (503, 'AI_UNAVAILABLE'))
        self.assertIsNotNone(r.data['job_id'])
        job = InspectionJob.objects.get()
        self.assertEqual((job.status, job.error_code), ('FAILED', 'AI_UNAVAILABLE'))
        # API-09로 조회하면 200 + FAILED
        r2 = self.client.get(f'{URL}{job.id}/')
        self.assertEqual((r2.status_code, r2.data['status'], r2.data['result']), (200, 'FAILED', None))

    # V17 FAILED 재검사 → 새 Job, retry_of_job_id, 같은 image_hash
    def test_V17_retry(self):
        failed = self.post('down.jpg').data['job_id']
        fake_ai.use('ng.jpg')                    # AI 서버가 다시 켜진 상황
        r = self.client.post(f'{URL}{failed}/retry/', {'request_id': 'req-002'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data['retry_of_job_id'], failed)
        new, old = InspectionJob.objects.get(pk=r.data['job_id']), InspectionJob.objects.get(pk=failed)
        self.assertEqual(new.image_hash, old.image_hash)
        again = self.client.post(f'{URL}{failed}/retry/', {'request_id': 'req-002'}, format='json')
        self.assertEqual((again.status_code, again.data['job_id']), (200, r.data['job_id']))

    # V18 SUCCESS 재검사 → 409 JOB_NOT_FAILED
    def test_V18_retry_success_job(self):
        ok = self.post().data['job_id']
        r = self.client.post(f'{URL}{ok}/retry/', {'request_id': 'req-x'}, format='json')
        self.assertEqual((r.status_code, r.data['error_code']), (409, 'JOB_NOT_FAILED'))

    # V19 범위 밖 bbox → 503 + job_id, FAILED·AI_RESPONSE_INVALID
    def test_V19_bad_response(self):
        r = self.post('badbox.jpg')
        self.assertEqual((r.status_code, r.data['error_code']), (503, 'AI_RESPONSE_INVALID'))
        self.assertEqual(InferenceEvent.objects.count(), 0)

    # V26 timeout → 504 + job_id, FAILED·AI_TIMEOUT
    def test_V26_timeout(self):
        r = self.post('slow.jpg')
        self.assertEqual((r.status_code, r.data['error_code']), (504, 'AI_TIMEOUT'))
        self.assertIsNotNone(r.data['job_id'])

    # V21 당일 현황 합계식 / V22 KST 경계
    def test_V21_V22_today(self):
        def live(user, decision, at=None, status='ENDED'):
            s = LiveSession.objects.create(user=user, device=device, ai_model_id=1)
            if status == 'ENDED':
                LiveSession.objects.filter(pk=s.pk).update(status=status, ended_at=timezone.now())
            return InferenceEvent.objects.create(
                session=s, source_mode='LIVE', ai_model_id=1, model_version='v1', rule_version='r2',
                ai_decision=decision, detection_count=0, image_width=640, image_height=480,
                inference_ms=1, occurred_at=at or timezone.now())
        device = Device.objects.create(camera_ref='CAM-01', display_ref='1번')
        self.assertEqual({k: v for k, v in self.client.get(f'{URL}today/').data.items()
                          if k not in ('date', 'as_of')},
                         {'timezone': 'Asia/Seoul', 'total': 0, 'ok': 0, 'ng': 0, 'unknown': 0,
                          'failed': None, 'in_progress': None})
        for d in ['OK'] * 3 + ['NG'] * 2 + ['UNKNOWN']:
            live(self.user, d)
        self.post('ng.jpg')                                   # 사진 검사는 안 셈
        live(operator('worker02'), 'NG')                      # 다른 작업자는 안 셈
        kst = ZoneInfo('Asia/Seoul')                          # KST 경계 (V22)
        today0 = datetime.combine(timezone.now().astimezone(kst).date(), datetime.min.time(), tzinfo=kst)
        live(self.user, 'NG', at=today0 - timedelta(seconds=1))
        live(self.user, 'NG', at=today0 + timedelta(days=1))
        live(self.user, 'NG', at=today0)
        live(self.user, 'OK', status='RUNNING')               # 진행 중인 검사도 셈
        r = self.client.get(f'{URL}today/').data
        self.assertEqual((r['date'], r['total'], r['ok'], r['ng'], r['unknown'], r['failed'], r['in_progress']),
                         (today0.date().isoformat(), 8, 4, 3, 1, None, None))

    # V20 새로고침 → API-10이 최근 Job
    def test_V20_current(self):
        self.assertEqual(self.client.get(f'{URL}current/').data, {'job': None})
        jid = self.post().data['job_id']
        self.assertEqual(self.client.get(f'{URL}current/').data['job']['job_id'], jid)

    # V29 3분 지난 PROCESSING → 조회 시 FAILED·INTERRUPTED
    def test_V29_stale(self):
        job = InspectionJob.objects.create(request_id='s', user=self.user, input_ref='s',
                                           image_hash='s', ai_model_id=1)
        InspectionJob.objects.filter(pk=job.pk).update(created_at=timezone.now() - timedelta(minutes=3))
        r = self.client.get(f'{URL}{job.id}/')
        self.assertEqual((r.data['status'], r.data['error_code']), ('FAILED', 'INTERRUPTED'))

    # 활성 모델 없음 → 503 NO_ACTIVE_MODEL, job_id null
    def test_no_active_model(self):
        from inspections.models import AiModel
        AiModel.objects.update(is_active=False)
        r = self.post()
        self.assertEqual((r.status_code, r.data['error_code'], r.data['job_id']), (503, 'NO_ACTIVE_MODEL', None))


@override_settings(MEDIA_ROOT=TMP_MEDIA, INSPECTION_ASYNC=False)   # [비동기] 이 파일은 동기 흐름 시험 (.env 값과 무관)
class DjangoToAiServerTest(APITestCase):
    """04 API-13 Django 호출 기준: 버전 불일치·서비스 키·연결 실패·시간 초과"""
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.client.force_authenticate(operator())
        p = patch_ai(); p.start(); self.addCleanup(p.stop)

    def post(self, name):
        fake_ai.use(name)
        return self.client.post(URL, {'image': img(name), 'request_id': name}, format='multipart')

    def test_version_mismatch(self):
        with mock.patch.object(fake_ai.ai_main, 'MODEL_VERSION', 'v2'):
            r = self.post('ng.jpg')
        self.assertEqual((r.status_code, r.data['error_code']), (503, 'AI_RESPONSE_INVALID'))
        self.assertEqual(InspectionJob.objects.get().status, 'FAILED')

    def test_wrong_service_key(self):
        with override_settings(AI_SERVICE_KEY='wrong'):
            r = self.post('ng.jpg')
        self.assertEqual(r.data['error_code'], 'AI_RESPONSE_INVALID')

    def test_ai_health(self):
        self.assertEqual(fake_ai._client.get('/health').json()['model_version'], 'v1')


class DecideRuleTest(TestCase):
    """FR-O-02 판정 규칙 r2: NG 대상 0·1·2·3·5·6, 4(rubber_glove_unused)는 미사용이라 제외"""
    fixtures = ['ai_model_initial']

    def decide(self, class_id, conf):
        model = AiModel.objects.get(is_active=True)
        resp = {'detections': [{'class_id': class_id, 'confidence': conf, 'bbox': [1, 1, 5, 5]}]}
        return services.decide(resp, model)[:2]

    def test_ng_classes(self):
        for c in (0, 1, 2, 3, 5, 6):
            self.assertEqual(self.decide(c, 0.8), ('NG', ['FOREIGN_OBJECT']), c)
            self.assertEqual(self.decide(c, 0.3), ('UNKNOWN', ['LOW_CONFIDENCE']), c)

    def test_class4_not_ng(self):
        self.assertEqual(self.decide(4, 0.9), ('OK', []))
