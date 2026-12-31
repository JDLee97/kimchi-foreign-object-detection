"""집계 API-23~26 (06 6.4절 A23~A26). 워커 없이 task_always_eager로 바로 실행"""
import uuid
from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from kombu.exceptions import OperationalError
from redis.exceptions import ConnectionError as RedisConnectionError
from rest_framework.test import APIClient

from config.celery import app as celery_app
from pipeline import aggregate
from pipeline.models import PipelineRun
from pipeline.tasks import run_pipeline

from .helpers import WarehouseMixin, user

URL = '/api/pipeline-runs/'
DAY = '2026-12-20'


class RunApiTest(WarehouseMixin, TestCase):
    fixtures = ['ai_model_initial', 'device_initial']
    client_class = APIClient

    def setUp(self):
        self.use_warehouse()
        self.client.force_authenticate(user('boss', 'ADMIN'))
        celery_app.conf.task_always_eager = True
        self.addCleanup(setattr, celery_app.conf, 'task_always_eager', False)

    def post(self, first=DAY, last=DAY):
        return self.client.post(URL, {'scope': {'date_from': first, 'date_to': last}}, format='json')

    def queued(self):
        """등록만 하고 워커는 아직 처리하지 않은 상태"""
        return patch.object(run_pipeline, 'delay')

    def broken(self, stage='gold'):
        return patch.dict(aggregate.STAGE_FUNCS, {stage: lambda run: 1 / 0})

    def failed_run(self, stage='gold'):
        with self.broken(stage), self.assertLogs('pipeline', 'ERROR'):
            return self.post().data['run_id']

    def detail(self, run_id):
        return self.client.get(f'{URL}{run_id}/').data

    def assertError(self, r, status, code):
        self.assertEqual((r.status_code, r.data['error_code']), (status, code))

    # ------------------------------------------------------------ API-23
    def test_A23_202(self):
        before = timezone.now()
        with self.queued() as delay:
            r = self.post('2026-12-16', '2026-12-22')
        run = PipelineRun.objects.get()
        delay.assert_called_once_with(run.pk)
        self.assertEqual((r.status_code, r.data), (202, {
            'run_id': str(run.run_id), 'status': 'RUNNING',
            'scope': {'date_from': '2026-12-16', 'date_to': '2026-12-22', 'source_mode': 'LIVE'},
            'cutoff_at': r.data['cutoff_at'], 'started_at': r.data['started_at']}))
        self.assertEqual(run.started_at - run.cutoff_at, timedelta(minutes=2))
        self.assertGreaterEqual(run.started_at, before)

    def test_A23_400(self):
        bodies = [{}, {'scope': {}}, {'scope': {'date_from': DAY}}, {'scope': 'x'},
                  {'scope': {'date_from': DAY, 'date_to': 'abc'}}, {'scope': {'date_from': DAY, 'date_to': '20261221'}},
                  {'scope': {'date_from': '2026-12-21', 'date_to': DAY}}]
        for body in bodies:
            with self.subTest(body):
                self.assertError(self.client.post(URL, body, format='json'), 400, 'VALIDATION_ERROR')
        self.assertEqual(PipelineRun.objects.count(), 0)

    def test_A23_409_running(self):
        with self.queued():
            self.post()
            self.assertError(self.post(), 409, 'RUN_IN_PROGRESS')
        self.assertEqual(PipelineRun.objects.count(), 1)

    def test_permissions(self):
        operator, anonymous = APIClient(), APIClient()
        operator.force_authenticate(user('worker', 'OPERATOR'))
        rid = uuid.uuid4()
        for method, url in (('post', URL), ('get', URL), ('get', f'{URL}{rid}/'), ('post', f'{URL}{rid}/retry/')):
            with self.subTest(url=url, method=method):
                self.assertError(getattr(operator, method)(url), 403, 'PERMISSION_DENIED')
                self.assertError(getattr(anonymous, method)(url), 401, 'TOKEN_INVALID')

    def test_queue_down(self):
        for exc in (OperationalError('down'), RedisConnectionError('down')):
            with patch.object(run_pipeline, 'delay', side_effect=exc):
                self.assertError(self.post(), 503, 'QUEUE_UNAVAILABLE')
        failed = PipelineRun.objects.order_by('pk').last()
        self.assertEqual((failed.status, failed.error_code), ('FAILED', 'QUEUE_UNAVAILABLE'))
        self.assertIsNotNone(failed.ended_at)
        with patch.object(run_pipeline, 'delay', side_effect=OperationalError('down')):
            self.assertError(self.client.post(f'{URL}{failed.run_id}/retry/'), 503, 'QUEUE_UNAVAILABLE')
        r = self.client.post(f'{URL}{failed.run_id}/retry/')                         # 복구 뒤 재처리
        self.assertEqual((r.status_code, self.detail(r.data['run_id'])['status']), (202, 'SUCCESS'))

    # ------------------------------------------------------------ 30분 넘은 실행 정리
    def test_stale_run_interrupted(self):
        def stuck(minutes):
            PipelineRun.objects.all().delete()
            return PipelineRun.objects.create(
                scope={'date_from': DAY, 'date_to': DAY}, cutoff_at=self.now,
                started_at=timezone.now() - timedelta(minutes=minutes),
                checkpoint={'bronze': {'status': 'SUCCESS'}, 'silver': {'status': 'RUNNING', 'error': None}})
        calls = {'list': lambda run: self.client.get(URL), 'detail': lambda run: self.client.get(f'{URL}{run.run_id}/'),
                 'create': lambda run: self.post()}
        for name, call in calls.items():
            with self.subTest(name), self.queued():
                run = stuck(31)
                self.assertLess(call(run).status_code, 300)
                run.refresh_from_db()
                self.assertEqual((run.status, run.error_code, run.checkpoint['silver']['status']),
                                 ('FAILED', 'INTERRUPTED', 'FAILED'))
        run = stuck(29)
        self.assertError(self.post(), 409, 'RUN_IN_PROGRESS')

    # ------------------------------------------------------------ API-24
    def test_A24_200(self):
        self.assertEqual(self.client.get(URL).data, {'latest_success': None, 'results': []})
        self.event('2026-12-20T01:00:00')
        ok, failed = self.post().data['run_id'], self.failed_run()
        r = self.client.get(URL)
        run = PipelineRun.objects.get(run_id=ok)
        self.assertEqual({k: v for k, v in r.data['latest_success'].items() if k != 'cutoff_at'},
                         {'run_id': ok, 'output_dir': f'warehouse/gold/summary/part-{run.pk}.json', 'row_count': 1})
        self.assertEqual([(x['run_id'], x['status'], x['error_code'], x['retry_of_run_id']) for x in r.data['results']],
                         [(failed, 'FAILED', 'GOLD_FAILED', None), (ok, 'SUCCESS', None, None)])
        only = self.client.get(URL + '?status=FAILED').data
        self.assertEqual(([x['run_id'] for x in only['results']], only['latest_success']['run_id']), ([failed], ok))
        self.assertError(self.client.get(URL + '?status=WRONG'), 400, 'VALIDATION_ERROR')

    # ------------------------------------------------------------ API-25
    def test_A25_200(self):
        self.event('2026-12-20T01:00:00')
        self.event('2026-12-20T02:00:00', 'NG', ['banana'])
        d = self.detail(self.post().data['run_id'])
        self.assertEqual((d['status'], d['error_code']), ('SUCCESS', None))
        self.assertEqual(d['checkpoint'], {
            'bronze': {'status': 'SUCCESS', 'in': 2, 'out': 2, 'error': None},
            'silver': {'status': 'SUCCESS', 'in': 2, 'out': 1, 'excluded': 1, 'error': None},
            'gold': {'status': 'SUCCESS', 'in': 1, 'out': 1, 'error': None},
            'publish': {'status': 'SUCCESS', 'in': 1, 'out': 1, 'error': None}})
        self.assertEqual(d['quality'], {'source': 2, 'clean': 1, 'excluded': 1, 'dead_letter': 1, 'matched': True})
        self.assertTrue(d['report_path'].startswith('warehouse/reports/'))

    def test_A25_quality_null(self):
        with self.queued():
            running = self.detail(self.post().data['run_id'])
        self.assertEqual((running['quality'], running['checkpoint']),
                         (None, {'bronze': {}, 'silver': {}, 'gold': {}, 'publish': {}}))
        PipelineRun.objects.all().delete()
        rid = self.post().data['run_id']
        for p in (self.root / 'reports').iterdir():
            p.unlink()
        self.assertEqual((self.detail(rid)['status'], self.detail(rid)['quality']), ('SUCCESS', None))

    def test_A25_404(self):
        for rid in (uuid.UUID(int=0), 'abc'):
            self.assertEqual(self.client.get(f'{URL}{rid}/').status_code, 404)
        self.assertError(self.client.get(f'{URL}{uuid.UUID(int=0)}/'), 404, 'NOT_FOUND')

    # ------------------------------------------------------------ API-26
    def test_A26_202(self):
        self.event('2026-12-20T01:00:00')
        failed = self.failed_run()
        r = self.client.post(f'{URL}{failed}/retry/')
        self.assertEqual((r.status_code, r.data['retry_of_run_id'], r.data['status']),
                         (202, uuid.UUID(failed), 'RUNNING'))
        self.assertEqual(self.detail(r.data['run_id'])['status'], 'SUCCESS')
        rows = self.client.get(URL).data['results']
        self.assertEqual([(x['status'], x['retry_of_run_id']) for x in rows], [('SUCCESS', failed), ('FAILED', None)])
        a, b = PipelineRun.objects.order_by('pk')
        self.assertEqual((a.scope, a.cutoff_at), (b.scope, b.cutoff_at))

    def test_A26_newer_success_uses_new_cutoff(self):
        self.event('2026-12-20T01:00:00')
        failed = self.failed_run()                                                   # Bronze·Silver는 성공
        PipelineRun.objects.update(cutoff_at=self.now - timedelta(minutes=30))
        self.event('2026-12-20T02:00:00', 'NG', recorded=self.now - timedelta(minutes=20))
        self.post()                                                                  # 더 늦은 기준 시각으로 성공
        self.assertEqual(self.mart()[0], {DAY: (1, 1, 0)})
        rid = self.client.post(f'{URL}{failed}/retry/').data['run_id']
        origin, newer, run = PipelineRun.objects.order_by('pk')
        self.assertEqual((run.run_id, run.status, run.retry_of_run, run.scope), (rid, 'SUCCESS', origin, origin.scope))
        self.assertGreater(run.cutoff_at, newer.cutoff_at)
        self.assertEqual(run.checkpoint['bronze']['parts'], [newer.pk, run.pk])      # 원래 파일을 이어 쓰지 않음
        self.assertEqual(self.mart()[0], {DAY: (1, 1, 0)})                           # 게시된 숫자가 줄지 않음

    def test_A26_errors(self):
        ok = self.post().data['run_id']
        self.assertError(self.client.post(f'{URL}{ok}/retry/'), 409, 'RUN_NOT_FAILED')
        self.assertError(self.client.post(f'{URL}{uuid.uuid4()}/retry/'), 404, 'NOT_FOUND')
        failed = self.failed_run()
        with self.queued():
            running = self.post().data['run_id']
            self.assertError(self.client.post(f'{URL}{running}/retry/'), 409, 'RUN_NOT_FAILED')
            self.assertError(self.client.post(f'{URL}{failed}/retry/'), 409, 'RUN_IN_PROGRESS')

    def test_cleanup_error_still_failed(self):
        # 파일 정리까지 실패해도 RUNNING으로 남지 않음 (남으면 30분 동안 집계가 막힘)
        self.event('2026-12-20T01:00:00')
        blocker = self.root / 'gold' / 'summary'                                     # 폴더 자리에 파일
        blocker.parent.mkdir(parents=True)
        blocker.touch()
        with self.assertLogs('pipeline', 'WARNING') as logs:
            failed = self.post().data['run_id']
        self.assertTrue(any('파일 정리 실패' in line for line in logs.output))
        d = self.detail(failed)
        self.assertEqual((d['status'], d['error_code'], d['checkpoint']['gold']['status']),
                         ('FAILED', 'GOLD_FAILED', 'FAILED'))
        blocker.unlink()
        rid = self.client.post(f'{URL}{failed}/retry/').data['run_id']
        run = PipelineRun.objects.get(run_id=rid)
        self.assertEqual((run.status, run.checkpoint['bronze']['parts']), ('SUCCESS', [run.pk]))
        self.assertEqual(self.mart()[0], {DAY: (1, 0, 0)})

    # ------------------------------------------------------------ 집계 → S06 현황
    def test_dashboard_reads_published_run(self):
        self.event('2026-12-20T01:00:00')
        self.event('2026-12-20T02:00:00', 'NG', ['branch'])
        url = f'/api/dashboard/daily/?date={DAY}'
        failed = self.failed_run()
        self.assertIsNone(self.client.get(url).data['total'])                        # 실패한 실행은 게시 안 함
        self.client.post(f'{URL}{failed}/retry/')
        d, latest = self.client.get(url).data, self.client.get(URL).data['latest_success']
        self.assertEqual((d['total'], d['ng_rate'], d['cutoff_at']), (2, 50.0, latest['cutoff_at']))
