"""
[비동기] Celery로 AI 추론을 워커가 처리 (INSPECTION_ASYNC=True)
- 워커 없이 시험: CELERY_TASK_ALWAYS_EAGER=True → delay()가 바로 실행됨
- on_commit 뒤에 등록되므로 captureOnCommitCallbacks(execute=True)로 실행
"""
from django.test import override_settings
from rest_framework.test import APITestCase

from config.celery import app as celery_app
from inspections.models import InspectionJob

from . import fake_ai
from .fake_ai import patch_ai
from .helpers import TMP_MEDIA, img, operator

URL = '/api/inspections/'


@override_settings(MEDIA_ROOT=TMP_MEDIA, INSPECTION_ASYNC=True)
class AsyncInspectionTest(APITestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.user = operator()
        self.client.force_authenticate(self.user)
        p = patch_ai()
        p.start()
        self.addCleanup(p.stop)
        celery_app.conf.task_always_eager = True
        self.addCleanup(setattr, celery_app.conf, 'task_always_eager', False)

    def post(self, name='sample.jpg', rid='req-a1'):
        fake_ai.use(name)
        with self.captureOnCommitCallbacks(execute=True) as cbs:
            r = self.client.post(URL, {'image': img(name), 'request_id': rid}, format='multipart')
        return r, cbs

    # 접수 → 202 PROCESSING 바로 응답, 워커가 끝내면 조회 시 SUCCESS
    def test_202_then_success(self):
        r, cbs = self.post()
        self.assertEqual((r.status_code, r.data['status']), (202, 'PROCESSING'))
        self.assertEqual(len(cbs), 1)                       # 작업 1건 등록
        got = self.client.get(f'{URL}{r.data["job_id"]}/')
        self.assertEqual(got.data['status'], 'SUCCESS')
        self.assertEqual(got.data['result']['final_decision'], 'NG')

    # AI 꺼짐 → 202, 워커에서 FAILED·AI_UNAVAILABLE (워커는 오류로 죽지 않음)
    def test_ai_down_failed(self):
        r, _ = self.post('down.jpg')
        self.assertEqual(r.status_code, 202)
        job = InspectionJob.objects.get()
        self.assertEqual((job.status, job.error_code), ('FAILED', 'AI_UNAVAILABLE'))

    # 같은 request_id 재전송 → 200 기존 Job, 작업 다시 등록 안 함
    def test_resend_no_second_task(self):
        first, _ = self.post()
        again, cbs = self.post()
        self.assertEqual((again.status_code, again.data['job_id']), (200, first.data['job_id']))
        self.assertEqual(len(cbs), 0)

    # 재검사도 202 → 워커가 처리
    def test_retry_async(self):
        failed, _ = self.post('down.jpg')
        fake_ai.use('ng.jpg')
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(f'{URL}{failed.data["job_id"]}/retry/', {'request_id': 'req-a2'}, format='json')
        self.assertEqual(r.status_code, 202)
        self.assertEqual(InspectionJob.objects.get(pk=r.data['job_id']).status, 'SUCCESS')
