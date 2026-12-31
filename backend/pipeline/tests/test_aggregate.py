"""집계 본체 (02 ERD 6장, 01 FR-D-02·04, 06 IT-06·07)"""
import json
from datetime import timedelta
from unittest.mock import patch

from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from inspections.models import AiModel, InferenceEvent
from pipeline import aggregate
from pipeline.models import MartDaily, MartDefectDaily, PipelineRun

from .helpers import WarehouseMixin

DAY = '2026-12-20'


class AggregateTest(WarehouseMixin, TestCase):
    fixtures = ['ai_model_initial', 'device_initial']

    def setUp(self):
        self.use_warehouse()

    def steps(self, run):
        return {k: v['status'] for k, v in run.checkpoint.items()}

    def lines(self, rel):
        return [json.loads(x) for x in (self.root / rel).read_text(encoding='utf-8').splitlines()]

    def retry(self, origin):
        return self.run_between(origin.scope['date_from'], origin.scope['date_to'], origin.cutoff_at,
                                retry_of_run=origin)

    # ------------------------------------------------------------ 정상 흐름
    def test_publish_counts(self):
        self.event('2026-12-20T01:00:00')
        self.event('2026-12-20T02:00:00', 'NG', ['branch', 'branch', 'leaf_paper'])
        self.event('2026-12-20T03:00:00', 'UNKNOWN', ['insect'])
        self.event('2026-12-20T04:00:00', 'NG', ['branch'], photo=True)              # 사진 검사는 제외
        run = self.run_between('2026-12-19', DAY)
        self.assertEqual((run.status, run.error_code), ('SUCCESS', None))
        self.assertEqual(self.mart(), ({DAY: (1, 1, 1)},                             # 0건인 12-19는 행 없음
                                       {(DAY, 'branch'): 2, (DAY, 'leaf_paper'): 1, (DAY, 'insect'): 1}))
        self.assertEqual({(m.run_id, m.failed_count) for m in MartDaily.objects.all()}, {(run.pk, 0)})
        self.assertEqual((run.row_count, run.output_dir, run.report_path),
                         (4, f'warehouse/gold/summary/part-{run.pk}.json', f'warehouse/reports/part-{run.pk}.json'))
        self.assertEqual({k: (v['in'], v['out']) for k, v in run.checkpoint.items()},
                         {'bronze': (3, 3), 'silver': (3, 3), 'gold': (3, 4), 'publish': (4, 4)})
        self.assertEqual(aggregate.read_report(run.pk),
                         {'source': 3, 'clean': 3, 'excluded': 0, 'dead_letter': 0, 'matched': True})

    def test_bronze_format_and_excluded_fields(self):
        e = self.event('2026-12-20T01:00:00', 'NG', ['branch'])
        run = self.run_between(DAY, DAY)
        row, = self.lines(f'bronze/inference_event/part-{run.pk}.jsonl')
        self.assertEqual(set(row), {'schema_version', 'source_table', 'source_pk', 'extracted_at',
                                    'pipeline_run_id', 'payload'})
        self.assertEqual((row['source_table'], row['source_pk'], row['pipeline_run_id']),
                         ('inference_event', str(e.pk), run.pk))
        self.assertTrue(row['extracted_at'].endswith('+00:00'))
        everything = ''.join(p.read_text(encoding='utf-8') for p in self.root.rglob('*.jsonl'))
        for banned in ('artifact_ref', 'final_best.pt', 'password', 'live01'):
            self.assertNotIn(banned, everything)

    # ------------------------------------------------------------ a) 증분 추출, 기간 전체 교체
    def test_incremental_keeps_published_numbers(self):
        self.event('2026-12-20T01:00:00', recorded=self.now - timedelta(hours=5))
        first = self.run_between(DAY, DAY, self.now - timedelta(hours=3))
        self.event('2026-12-20T02:00:00', 'NG', ['branch'], recorded=self.now - timedelta(hours=2))
        second = self.run_between(DAY, DAY, self.now - timedelta(hours=1))
        self.assertEqual((second.checkpoint['bronze']['out'], second.checkpoint['silver']['in']), (1, 2))
        self.assertEqual(second.checkpoint['bronze']['parts'], [first.pk, second.pk])
        self.assertEqual(self.mart()[0], {DAY: (1, 1, 0)})
        third = self.run_between(DAY, DAY)                                           # 새 결과 없이 다시 실행
        self.assertEqual((third.checkpoint['bronze']['out'], self.mart()[0]), (0, {DAY: (1, 1, 0)}))

    def test_cutoff_is_inclusive_once(self):
        cut = self.now - timedelta(hours=3)
        self.event('2026-12-20T01:00:00', recorded=cut)                              # 기준 시각과 같으면 이번에 포함
        self.event('2026-12-20T02:00:00', recorded=cut + timedelta(microseconds=1))  # 다음 실행에서 포함
        self.run_between(DAY, DAY, cut)
        self.assertEqual(self.mart()[0], {DAY: (1, 0, 0)})
        run = self.run_between(DAY, DAY)
        self.assertEqual((self.mart()[0], run.checkpoint['silver']['excluded']), ({DAY: (2, 0, 0)}, 0))

    def test_rows_after_cutoff_excluded(self):
        # 더 늦은 기준 시각의 Bronze 파일이 이미 있어도, 이번 기준 시각 뒤에 저장된 결과는 읽지 않음
        for hours in (5, 3, 1):
            self.event('2026-12-20T01:00:00', recorded=self.now - timedelta(hours=hours))
        first = self.run_between(DAY, DAY, self.now - timedelta(hours=4))
        self.run_between(DAY, DAY)
        run = self.run_between(DAY, DAY, self.now - timedelta(hours=2))
        self.assertEqual((run.checkpoint['bronze']['parts'], run.checkpoint['silver']['in']), ([first.pk, run.pk], 2))

    def test_other_dates_kept(self):
        for day in ('19', '20', '21'):
            self.event(f'2026-12-{day}T01:00:00')
        first = self.run_between('2026-12-19', '2026-12-21')
        InferenceEvent.objects.update(ai_decision='NG')
        self.run_between(DAY, DAY)
        self.assertEqual(self.mart()[0], {'2026-12-19': (1, 0, 0), DAY: (1, 0, 0), '2026-12-21': (1, 0, 0)})
        self.assertEqual(MartDaily.objects.filter(run=first).count(), 2)             # 고른 날짜만 새 실행이 게시

    def test_failed_run_range_is_extracted_again(self):
        self.event('2026-12-20T01:00:00', recorded=self.now - timedelta(hours=5))
        with patch.dict(aggregate.STAGE_FUNCS, silver=lambda run: 1 / 0), self.assertLogs('pipeline', 'ERROR'):
            self.run_between(DAY, DAY, self.now - timedelta(hours=3))
        run = self.run_between(DAY, DAY)
        self.assertEqual((run.checkpoint['bronze']['out'], self.mart()[0]), (1, {DAY: (1, 0, 0)}))

    # ------------------------------------------------------------ b) 이전 파일이 없으면 전체 다시 추출
    def test_missing_part_full_extract(self):
        self.event('2026-12-20T01:00:00', 'NG', ['branch'], recorded=self.now - timedelta(hours=5))
        first = self.run_between(DAY, DAY, self.now - timedelta(hours=3))
        self.event('2026-12-20T02:00:00', recorded=self.now - timedelta(hours=2))
        for source in ('inference_event', 'detection_result', 'ai_model'):
            with self.subTest(source):
                (self.root / f'bronze/{source}/part-{first.pk}.jsonl').unlink(missing_ok=True)
                PipelineRun.objects.exclude(pk=first.pk).update(cutoff_at=self.now + timedelta(days=1))
                run = self.run_between(DAY, DAY)
                self.assertEqual((run.checkpoint['bronze']['out'], run.checkpoint['bronze']['parts']), (2, [run.pk]))
                self.assertEqual(self.mart(), ({DAY: (1, 1, 0)}, {(DAY, 'branch'): 1}))
        MartDaily.objects.all().delete()
        self.event('2026-12-20T03:00:00', recorded=self.now + timedelta(minutes=1))
        again = self.run_between(DAY, DAY, self.now + timedelta(minutes=2))          # 전체 추출한 실행에서 이어서 새 1건만
        self.assertEqual((again.checkpoint['bronze']['out'], self.mart()[0]), (1, {DAY: (2, 1, 0)}))

    def test_duplicate_event_counted_once(self):
        self.event('2026-12-20T01:00:00', 'NG', ['branch'])
        real = aggregate.bronze

        def twice(run):
            result = real(run)
            for source in ('inference_event', 'detection_result'):
                path = self.root / f'bronze/{source}/part-{run.pk}.jsonl'
                path.write_text(path.read_text() * 2)
            return result
        with patch.dict(aggregate.STAGE_FUNCS, bronze=twice):
            run = self.run_between(DAY, DAY)
        self.assertEqual(self.mart(), ({DAY: (0, 1, 0)}, {(DAY, 'branch'): 1}))
        self.assertEqual(aggregate.read_report(run.pk),
                         {'source': 2, 'clean': 1, 'excluded': 1, 'dead_letter': 0, 'matched': True})

    # ------------------------------------------------------------ c) Dead Letter, 필수값
    def test_dead_letter_whole_event(self):
        self.event('2026-12-20T01:00:00')
        self.event('2026-12-20T02:00:00', 'NG', ['branch', 'banana'])                # 모르는 유형
        self.event('2026-12-20T03:00:00', 'NG', ['branch'], count=2)                 # 박스 수가 다름
        run = self.run_between(DAY, DAY)
        self.assertEqual((run.status, self.mart()), ('SUCCESS', ({DAY: (1, 0, 0)}, {})))
        dead = self.lines(f'dead_letter/inference_event/part-{run.pk}.jsonl')
        self.assertEqual(sorted(d['reason'] for d in dead), ['BOX_COUNT_MISMATCH', 'UNKNOWN_CLASS'])
        self.assertEqual(len(self.lines(f'dead_letter/detection_result/part-{run.pk}.jsonl')), 3)
        self.assertEqual(aggregate.read_report(run.pk),
                         {'source': 3, 'clean': 1, 'excluded': 2, 'dead_letter': 2, 'matched': True})

    def test_class_map_of_each_model(self):
        other = AiModel.objects.create(model_key='kimchi', model_version='v2', artifact_ref='x', rule_version='r2',
                                       class_map={'0': 'stone'}, model_config={})
        self.event('2026-12-20T01:00:00', 'NG', ['stone'], model=other)
        self.event('2026-12-20T02:00:00', 'NG', ['stone'])                           # v1에는 없는 이름
        self.run_between(DAY, DAY)
        self.assertEqual(self.mart(), ({DAY: (0, 1, 0)}, {(DAY, 'stone'): 1}))

    def null_bronze(self, field):
        real = aggregate.bronze

        def broken(run):
            result = real(run)
            path = self.root / f'bronze/inference_event/part-{run.pk}.jsonl'
            rows = [json.loads(x) for x in path.read_text().splitlines()]
            rows[0]['payload'][field] = None
            path.write_text(''.join(json.dumps(r) + '\n' for r in rows))
            return result
        return patch.dict(aggregate.STAGE_FUNCS, bronze=broken)

    def test_required_null_fails_run_and_retry_reextracts(self):                     # IT-07
        self.event('2026-12-20T01:00:00')
        ok = self.run_between(DAY, DAY, self.now - timedelta(minutes=30))
        self.event('2026-12-20T02:00:00', recorded=self.now - timedelta(minutes=10))
        for field in aggregate.REQUIRED:
            with self.subTest(field), self.null_bronze(field), self.assertLogs('pipeline', 'ERROR'):
                failed = self.run_between(DAY, DAY)
                self.assertEqual((failed.status, failed.error_code), ('FAILED', 'SILVER_REQUIRED_NULL'))
        self.assertIn(field, failed.checkpoint['silver']['error'])
        self.assertEqual(self.steps(failed), {'bronze': 'SUCCESS', 'silver': 'FAILED'})
        self.assertEqual((self.mart()[0], MartDaily.objects.get().run_id), ({DAY: (1, 0, 0)}, ok.pk))   # 직전 결과
        before = PipelineRun.objects.filter(pk=failed.pk).values().get()
        again = self.retry(failed)
        self.assertEqual((again.status, self.mart()[0]), ('SUCCESS', {DAY: (2, 0, 0)}))
        self.assertEqual((again.retry_of_run_id, again.cutoff_at), (failed.pk, failed.cutoff_at))
        self.assertEqual(PipelineRun.objects.filter(pk=failed.pk).values().get(), before)    # 원래 실행은 그대로

    # ------------------------------------------------------------ d) 건수 불일치
    def test_count_mismatch_not_published(self):
        self.event('2026-12-20T01:00:00')
        ok = self.run_between(DAY, DAY, self.now - timedelta(minutes=30))
        self.event('2026-12-20T02:00:00', recorded=self.now - timedelta(minutes=10))
        real = aggregate._read_silver
        with patch.object(aggregate, '_read_silver', lambda name, pk: real(name, pk)[1:]), \
                self.assertLogs('pipeline', 'ERROR'):
            run = self.run_between(DAY, DAY)
        self.assertEqual((run.status, run.error_code, run.checkpoint['gold']['status']),
                         ('FAILED', 'COUNT_MISMATCH', 'FAILED'))
        self.assertEqual(aggregate.read_report(run.pk),
                         {'source': 2, 'clean': 1, 'excluded': 0, 'dead_letter': 0, 'matched': False})
        self.assertEqual(run.report_path, f'warehouse/reports/part-{run.pk}.json')
        self.assertEqual((self.mart()[0], MartDaily.objects.get().run_id), ({DAY: (1, 0, 0)}, ok.pk))
        self.assertEqual((self.retry(run).status, self.mart()[0]), ('SUCCESS', {DAY: (2, 0, 0)}))

    # ------------------------------------------------------------ e) 게시
    def test_same_period_twice_same_numbers(self):
        self.event('2026-12-20T01:00:00', 'NG', ['branch'])
        self.run_between(DAY, DAY)
        before = self.mart()
        self.run_between(DAY, DAY)
        self.assertEqual(self.mart(), before)

    def test_publish_failure_rolls_back(self):
        self.event('2026-12-20T01:00:00', 'NG', ['branch'])
        ok = self.run_between(DAY, DAY)
        with patch.object(MartDefectDaily.objects, 'bulk_create', side_effect=RuntimeError('db')), \
                self.assertLogs('pipeline', 'ERROR'):
            run = self.run_between(DAY, DAY)
        self.assertEqual((run.status, run.error_code, run.checkpoint['publish']['error']),
                         ('FAILED', 'PUBLISH_FAILED', 'RuntimeError'))
        self.assertEqual(self.mart(), ({DAY: (0, 1, 0)}, {(DAY, 'branch'): 1}))
        self.assertEqual(MartDaily.objects.get().run_id, ok.pk)

    # ------------------------------------------------------------ f) KST 날짜 경계
    def test_kst_midnight(self):
        self.event('2026-12-19T14:59:59')                                            # 12-19 23:59:59 KST
        self.event('2026-12-19T15:00:00', 'NG', ['branch'])                          # 12-20 00:00:00 KST
        self.event('2026-12-20T14:59:59', 'UNKNOWN')                                 # 12-20 23:59:59 KST
        self.event('2026-12-20T15:00:00')                                            # 12-21 00:00:00 KST
        self.run_between(DAY, DAY)
        self.assertEqual(self.mart(), ({DAY: (0, 1, 1)}, {(DAY, 'branch'): 1}))
        self.run_between('2026-12-19', '2026-12-21')
        self.assertEqual(self.mart()[0], {'2026-12-19': (1, 0, 0), DAY: (0, 1, 1), '2026-12-21': (1, 0, 0)})

    # ------------------------------------------------------------ g) 단계 실패, 늦게 도착한 작업
    def test_each_stage_failure(self):
        self.event('2026-12-20T01:00:00')
        for i, stage in enumerate(aggregate.STAGES):
            def boom(run):
                raise OSError('disk full')
            with self.subTest(stage), patch.dict(aggregate.STAGE_FUNCS, {stage: boom}), \
                    self.assertLogs('pipeline', 'ERROR'):
                run = self.run_between(DAY, DAY)
                self.assertEqual((run.status, run.error_code), ('FAILED', f'{stage.upper()}_FAILED'))
                self.assertEqual(self.steps(run), {**dict.fromkeys(aggregate.STAGES[:i], 'SUCCESS'), stage: 'FAILED'})
                self.assertEqual(run.checkpoint[stage]['error'], 'OSError')
                self.assertIsNotNone(run.ended_at)
                self.assertEqual(self.mart(), ({}, {}))

    def test_late_worker_does_nothing(self):
        self.event('2026-12-20T01:00:00')
        run = self.run_between(DAY, DAY, status='FAILED', error_code='INTERRUPTED', ended_at=timezone.now())
        self.assertEqual((run.status, run.checkpoint, self.mart(), list(self.root.iterdir())),
                         ('FAILED', {}, ({}, {}), []))

    def test_interrupted_while_running(self):
        self.event('2026-12-20T01:00:00')
        for stage in ('silver', 'publish'):
            real = aggregate.STAGE_FUNCS[stage]

            def interrupted(run):
                PipelineRun.objects.filter(pk=run.pk).update(status='FAILED', error_code='INTERRUPTED',
                                                             ended_at=timezone.now())
                return real(run)
            with self.subTest(stage), patch.dict(aggregate.STAGE_FUNCS, {stage: interrupted}):
                run = self.run_between(DAY, DAY)
                self.assertEqual((run.status, run.error_code, self.mart()), ('FAILED', 'INTERRUPTED', ({}, {})))

    # ------------------------------------------------------------ 재처리
    def fail_at(self, stage):
        with patch.dict(aggregate.STAGE_FUNCS, {stage: lambda run: 1 / 0}), self.assertLogs('pipeline', 'ERROR'):
            return self.run_between(DAY, DAY)

    def test_retry_from_failed_stage(self):
        self.event('2026-12-20T01:00:00', 'NG', ['branch'])
        for i, stage in enumerate(aggregate.STAGES):
            with self.subTest(stage):
                failed = self.fail_at(stage)
                called = []
                funcs = {s: (lambda run, s=s, f=f: (called.append(s), f(run))[1])
                         for s, f in aggregate.STAGE_FUNCS.items()}
                with patch.dict(aggregate.STAGE_FUNCS, funcs):
                    run = self.retry(failed)
                self.assertEqual((run.status, tuple(called)), ('SUCCESS', aggregate.STAGES[i:]))
                self.assertEqual(self.mart(), ({DAY: (0, 1, 0)}, {(DAY, 'branch'): 1}))
                self.assertEqual(MartDaily.objects.get().run_id, run.pk)
                self.assertTrue(aggregate.read_report(run.pk)['matched'])
                self.assertTrue(aggregate._bronze_exists(run.checkpoint['bronze']['parts']))
                self.assertNotIn(failed.pk, run.checkpoint['bronze']['parts'])

    def test_retry_without_files_starts_from_bronze(self):
        self.event('2026-12-20T01:00:00')
        failed = self.fail_at('gold')
        (self.root / f'silver/inference_event/part-{failed.pk}.parquet').unlink()
        run = self.retry(failed)
        self.assertEqual((run.status, run.checkpoint['bronze']['parts'], self.mart()[0]),
                         ('SUCCESS', [run.pk], {DAY: (1, 0, 0)}))

    def test_failed_stage_leaves_no_partial_files(self):
        self.event('2026-12-20T01:00:00')
        with patch.object(aggregate.pq, 'write_table', side_effect=[None, OSError('disk full')]), \
                self.assertLogs('pipeline', 'ERROR'):
            run = self.run_between(DAY, DAY)
        self.assertEqual(run.error_code, 'SILVER_FAILED')
        self.assertEqual({p.relative_to(self.root).parts[0] for p in self.root.rglob('*') if p.is_file()}, {'bronze'})

    # ------------------------------------------------------------ 테이블 제약 (03 4장)
    def test_constraints(self):
        run = self.run_between(DAY, DAY)
        bad = [lambda: PipelineRun.objects.filter(pk=run.pk).update(row_count=-1),
               lambda: MartDaily.objects.create(run=run, inspected_date=DAY, ng_count=-1),
               lambda: MartDefectDaily.objects.create(run=run, inspected_date=DAY, class_label='a', box_count=-1),
               lambda: [MartDaily.objects.create(run=run, inspected_date=DAY) for _ in range(2)],
               lambda: [MartDefectDaily.objects.create(run=run, inspected_date=DAY, class_label='a') for _ in range(2)],
               lambda: PipelineRun.objects.create(scope=None, cutoff_at=self.now, started_at=self.now)]
        for i, make in enumerate(bad):
            with self.subTest(i), self.assertRaises(IntegrityError), transaction.atomic():
                make()


class MigrationTest(TransactionTestCase):
    """기존 pipeline_run 행이 있어도 0002가 적용됨"""

    def test_existing_row(self):
        def go(name):
            executor = MigrationExecutor(connection)
            executor.migrate([('pipeline', name)])
            return executor.loader.project_state([('pipeline', name)]).apps.get_model('pipeline', 'PipelineRun')
        old = go('0001_initial')
        self.addCleanup(go, '0002_aggregation')
        now = timezone.now()
        pk = old.objects.create(cutoff_at=now, started_at=now, ended_at=now, status='FAILED', error_code='X').pk
        run = go('0002_aggregation').objects.get(pk=pk)
        self.assertEqual((run.scope, run.retry_of_run_id, run.output_dir, run.row_count), ({}, None, None, None))
        run.delete()
