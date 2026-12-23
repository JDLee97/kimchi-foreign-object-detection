"""
[비동기] Celery로 AI 추론을 워커가 처리 (INSPECTION_ASYNC=True)
- 워커 없이 시험: CELERY_TASK_ALWAYS_EAGER=True → delay()가 바로 실행됨
- Redis 연결 실패: delay()가 예외를 내도록 바꿔서 503 QUEUE_UNAVAILABLE 확인
"""
from unittest.mock import patch

from django.test import override_settings
from kombu.exceptions import OperationalError
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APITestCase

from config.celery import app as celery_app
from inspections.models import InspectionJob
from inspections.tasks import run_inspection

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
        with patch.object(run_inspection, 'delay', wraps=run_inspection.delay) as delay:
            r = self.client.post(URL, {'image': img(name), 'request_id': rid}, format='multipart')
        return r, delay

    def queue_down(self, exc):
        return patch.object(run_inspection, 'delay', side_effect=exc)

    def check_queue_unavailable(self, r, request_id):
        self.assertEqual((r.status_code, r.data['error_code'], r.data['request_id']),
                         (503, 'QUEUE_UNAVAILABLE', request_id))
        job = InspectionJob.objects.get(pk=r.data['job_id'])
        self.assertEqual((job.status, job.error_code), ('FAILED', 'QUEUE_UNAVAILABLE'))
        self.assertIsNotNone(job.finished_at)
        return job

    # 접수 → 202 PROCESSING 바로 응답, 워커가 끝내면 조회 시 SUCCESS
    def test_202_then_success(self):
        r, delay = self.post()
        self.assertEqual((r.status_code, r.data['status']), (202, 'PROCESSING'))
        delay.assert_called_once_with(r.data['job_id'])     # 작업 1건 등록
        got = self.client.get(f'{URL}{r.data["job_id"]}/')
        self.assertEqual(got.data['status'], 'SUCCESS')
        self.assertEqual(got.data['result']['ai_decision'], 'NG')

    # AI 꺼짐 → 202, 워커에서 FAILED·AI_UNAVAILABLE (워커는 오류로 죽지 않음)
    def test_ai_down_failed(self):
        r, _ = self.post('down.jpg')
        self.assertEqual(r.status_code, 202)
        job = InspectionJob.objects.get()
        self.assertEqual((job.status, job.error_code), ('FAILED', 'AI_UNAVAILABLE'))

    # 같은 request_id 재전송 → 200 기존 Job, 작업 다시 등록 안 함
    def test_resend_no_second_task(self):
        first, _ = self.post()
        again, delay = self.post()
        self.assertEqual((again.status_code, again.data['job_id']), (200, first.data['job_id']))
        delay.assert_not_called()

    # 재검사도 202 → 워커가 처리
    def test_retry_async(self):
        failed, _ = self.post('down.jpg')
        fake_ai.use('ng.jpg')
        r = self.client.post(f'{URL}{failed.data["job_id"]}/retry/', {'request_id': 'req-a2'}, format='json')
        self.assertEqual(r.status_code, 202)
        self.assertEqual(InspectionJob.objects.get(pk=r.data['job_id']).status, 'SUCCESS')

    # Redis 꺼짐 (API-08) → 503, Job은 PROCESSING에 남지 않고 FAILED
    def test_submit_queue_down(self):
        with self.queue_down(OperationalError('redis down')):
            r = self.client.post(URL, {'image': img('ng.jpg'), 'request_id': 'req-q1'}, format='multipart')
        self.check_queue_unavailable(r, 'req-q1')

    # Redis 꺼짐 (API-12) → 503, 새 Job만 FAILED. Redis 복구 뒤 다시 재검사 가능
    def test_retry_queue_down(self):
        failed, _ = self.post('down.jpg')
        fake_ai.use('ng.jpg')
        url = f'{URL}{failed.data["job_id"]}/retry/'
        with self.queue_down(RedisConnectionError('redis down')):
            r = self.client.post(url, {'request_id': 'req-q2'}, format='json')
        job = self.check_queue_unavailable(r, 'req-q2')
        self.assertEqual(str(job.retry_of_job_id), failed.data['job_id'])
        again = self.client.post(f'{URL}{job.id}/retry/', {'request_id': 'req-q3'}, format='json')
        self.assertEqual(again.status_code, 202)
        self.assertEqual(InspectionJob.objects.get(pk=again.data['job_id']).status, 'SUCCESS')
