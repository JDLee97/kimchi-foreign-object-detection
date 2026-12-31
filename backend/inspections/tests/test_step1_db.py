"""
[STEP 1 · 3회차] DB 제약 검증 = 06_01 DB설계검증 D02~D09, D12~D14 + V31
DB가 직접 거절하는지 보려고 ORM 검증(full_clean) 없이 바로 save/SQL을 실행한다.
"""
import uuid
from datetime import timedelta

from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase
from django.utils import timezone

from accounts.models import User
from inspections.models import AiModel, DetectionResult, InferenceEvent, InspectionJob
from pipeline.models import PipelineRun


def make_world():
    model = AiModel.objects.get(pk=1)
    worker = User.objects.create(username='worker01', name='김작업', email='w1@example.com', role='OPERATOR',
                                 account_status='ACTIVE', is_active=True)
    newbie = User.objects.create(username='newbie', name='신입', email='new@example.com')
    job = InspectionJob.objects.create(request_id='req-001', user=worker, input_ref='a.jpg',
                                       image_hash='h' * 64, ai_model=model)
    event = InferenceEvent.objects.create(
        job=job, image_hash=job.image_hash, inference_ms=30, input_ref=job.input_ref,
        ai_model=model, model_version='v1', rule_version='r1', ai_decision='NG',
        reasons=['FOREIGN_OBJECT'], detection_count=1,
        image_width=640, image_height=480, occurred_at=job.created_at)
    DetectionResult.objects.create(event=event, detection_index=0, class_id=3,
                                   class_label='insect', confidence=0.8, bbox=[10, 20, 40, 60])
    return model, worker, newbie, job, event


class DbConstraintTest(TestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.model, self.worker, self.newbie, self.job, self.event = make_world()

    def assertRejected(self, fn):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                fn()

    def test_D02_job_same_request_id(self):
        self.assertRejected(lambda: InspectionJob.objects.create(
            request_id='req-001', user=self.worker, input_ref='b.jpg', image_hash='x' * 64,
            ai_model=self.model))

    def test_D03_second_event_for_job(self):
        def f():
            e = InferenceEvent.objects.get(pk=self.event.pk)
            e.pk = uuid.uuid4()
            e.save(force_insert=True)
        self.assertRejected(f)

    def test_D05_ai_decision_failed(self):
        self.assertRejected(lambda: InferenceEvent.objects.filter(pk=self.event.pk)
                            .update(ai_decision='FAILED'))

    def test_D06_failed_without_error_code(self):
        self.assertRejected(lambda: InspectionJob.objects.filter(pk=self.job.pk)
                            .update(status='FAILED', finished_at=timezone.now()))

    def test_D07_active_without_role(self):
        self.assertRejected(lambda: User.objects.filter(pk=self.newbie.pk)
                            .update(account_status='ACTIVE'))

    def test_D08_same_detection_index(self):
        self.assertRejected(lambda: DetectionResult.objects.create(
            event=self.event, detection_index=0, class_id=0, class_label='leaf_paper',
            confidence=0.5, bbox=[0, 0, 1, 1]))

    def test_D12_run_failed_without_error(self):
        now = timezone.now()
        self.assertRejected(lambda: PipelineRun.objects.create(
            status='FAILED', scope={}, cutoff_at=now, started_at=now, ended_at=now))

    def test_D13_two_running(self):
        now = timezone.now()
        PipelineRun.objects.create(scope={}, cutoff_at=now, started_at=now)
        self.assertRejected(lambda: PipelineRun.objects.create(scope={}, cutoff_at=now, started_at=now))

    def test_extra_finished_before_created(self):
        self.assertRejected(lambda: InspectionJob.objects.filter(pk=self.job.pk).update(
            status='SUCCESS', finished_at=self.job.created_at - timedelta(seconds=1)))


class DbForeignKeyTest(TransactionTestCase):
    """D09: SQLite는 FK 검사를 commit 때 하므로 TransactionTestCase로 실제 commit까지 확인"""

    def test_D09_delete_ai_model_by_sql(self):
        call_command('loaddata', 'ai_model_initial', verbosity=0)
        make_world()
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as c:
                    c.execute('DELETE FROM ai_model WHERE id = 1')


class SettingsTest(TestCase):
    def test_D14_wal(self):
        # 테스트 DB는 메모리라 WAL이 안 됨 → settings 값만 확인 (실제 파일 DB는 README 방법으로 확인)
        # [DB 교체] WAL은 SQLite 전용. PostgreSQL은 기본으로 읽기·쓰기 동시 처리(MVCC)라 확인할 것 없음
        if connection.vendor != 'sqlite':
            self.skipTest('SQLite 전용 설정')
        from django.conf import settings
        self.assertIn('journal_mode=WAL', settings.DATABASES['default']['OPTIONS']['init_command'])

    def test_V31_create_admin(self):
        call_command('create_admin', username='admin', name='관리자', email='admin@example.com',
                     password='Admin!2345', verbosity=0)
        u = User.objects.get(username='admin')
        self.assertEqual((u.account_status, u.role, u.is_active, u.is_staff, u.is_superuser),
                         ('ACTIVE', 'ADMIN', True, False, False))
        self.assertEqual(User.objects.count(), 1)


class SchemaTest(TestCase):
    """D01: 03 테이블명세서 1~6절 컬럼이 실제 테이블에 다 있는지"""
    EXPECTED = {
        'app_user': 'id username name email password role account_status is_active created_at approved_by_id approved_at deactivated_at',
        'ai_model': 'id model_key model_version artifact_ref class_map rule_version model_config created_at applied_at training_info is_active',
        'inspection_job': 'id request_id user_id task source_mode input_ref image_hash status created_at started_at finished_at durations_ms error_code error_message retry_of_job_id ai_model_id',
        'inference_event': 'id job_id session_id image_hash inference_ms task source_mode input_ref result_ref ai_model_id model_version rule_version predicted_label confidence ai_decision reasons details detection_count image_width image_height occurred_at recorded_at',
        'device': 'id camera_ref display_ref config_status last_connected_at',
        'live_session': 'id user_id device_id ai_model_id status camera_status started_at ended_at',
        'detection_result': 'id event_id detection_index class_id class_label confidence bbox',
        'pipeline_run': 'id run_id status cutoff_at checkpoint started_at ended_at error_code report_path',
    }

    def test_D01_columns(self):
        # [DB 교체] PRAGMA(SQLite 전용) 대신 Django introspection → SQLite·PostgreSQL 둘 다 동작
        with connection.cursor() as c:
            def columns(table):
                return {col.name for col in connection.introspection.get_table_description(c, table)}
            for table, cols in self.EXPECTED.items():
                self.assertEqual(set(cols.split()) - columns(table), set(), table)
            # 이번에 새로 만들거나 컬럼을 지운 테이블은 문서에 없는 컬럼도 없어야 함
            for table in ('device', 'live_session', 'inference_event'):
                self.assertEqual(columns(table), set(self.EXPECTED[table].split()), table)
            # [문서-S1-01] Django가 자동으로 만드는 컬럼 5개는 문서(02_03, D01 기대값)에 없음
            self.assertEqual(columns('app_user') - set(self.EXPECTED['app_user'].split()),
                             {'last_login', 'is_superuser', 'first_name', 'last_name', 'is_staff'})


class KpiSqlTest(TestCase):
    """D10·D11: 06_01 2절 샘플 데이터 + 03_02 1절 집계 SQL"""
    fixtures = ['ai_model_initial']
    SQL = """
    SELECT
      COUNT(*)                                                               AS total,
      COUNT(*) FILTER (WHERE j.status='SUCCESS' AND e.ai_decision='OK')      AS ok,
      COUNT(*) FILTER (WHERE j.status='SUCCESS' AND e.ai_decision='NG')      AS ng,
      COUNT(*) FILTER (WHERE j.status='SUCCESS' AND e.ai_decision='UNKNOWN') AS unknown,
      COUNT(*) FILTER (WHERE j.status='FAILED')                              AS failed,
      COUNT(*) FILTER (WHERE j.status='PROCESSING')                          AS in_progress
    FROM inspection_job j
    LEFT JOIN inference_event e ON e.job_id = j.id
    WHERE j.user_id = %s AND j.created_at >= %s AND j.created_at < %s
    """   # 03_02 1절 SQL 그대로, 자리표시만 :name → %s [문서-S1-10]

    def setUp(self):
        from zoneinfo import ZoneInfo
        self.UTC = ZoneInfo('UTC')
        kst = ZoneInfo('Asia/Seoul')
        self.today = timezone.now().astimezone(kst).replace(hour=0, minute=0, second=0, microsecond=0)
        model = AiModel.objects.get(pk=1)
        self.w1 = User.objects.create(username='worker01', name='작업자1', email='w1@example.com', role='OPERATOR',
                                      account_status='ACTIVE', is_active=True)
        w2 = User.objects.create(username='worker02', name='작업자2', email='w2@example.com', role='OPERATOR',
                                 account_status='ACTIVE', is_active=True)

        def job(user, n, at, status, decision=None, err=None, dets=()):
            j = InspectionJob.objects.create(request_id=f'r{n}', user=user, input_ref=f'{n}.jpg',
                                             image_hash=f'{n:064d}', ai_model=model)
            fin = None if status == 'PROCESSING' else at + timedelta(seconds=1)
            InspectionJob.objects.filter(pk=j.pk).update(created_at=at, status=status,
                                                         finished_at=fin, error_code=err)
            if decision:
                e = InferenceEvent.objects.create(
                    job=j, image_hash=j.image_hash, inference_ms=30, input_ref=j.input_ref,
                    ai_model=model, model_version='v1', rule_version='r1', ai_decision=decision,
                    reasons=[], detection_count=len(dets),
                    image_width=640, image_height=480, occurred_at=at)
                for i, conf in enumerate(dets):
                    DetectionResult.objects.create(event=e, detection_index=i, class_id=3,
                                                   class_label='insect', confidence=conf, bbox=[0, 0, 10, 10])

        t = lambda h, m=0: self.today + timedelta(hours=h, minutes=m)
        job(self.w1, 1, t(0), 'SUCCESS', 'OK')                    # 오늘 00:00:00 KST
        for n in range(2, 6):
            job(self.w1, n, t(9, n), 'SUCCESS', 'OK')
        job(self.w1, 6, t(10), 'SUCCESS', 'NG', dets=(0.8,))
        job(self.w1, 7, t(10, 5), 'SUCCESS', 'NG', dets=(0.7, 0.6))
        job(self.w1, 8, t(10, 10), 'SUCCESS', 'UNKNOWN', dets=(0.3,))
        job(self.w1, 9, t(11), 'FAILED', err='AI_UNAVAILABLE')
        job(self.w1, 10, t(11, 5), 'PROCESSING')
        job(self.w1, 11, self.today - timedelta(minutes=1), 'SUCCESS', 'OK')   # 어제 23:59 KST
        job(w2, 12, t(9), 'FAILED', err='AI_UNAVAILABLE')

    def test_D10_D11_today_counts(self):
        utc = lambda d: d.astimezone(self.UTC).strftime('%Y-%m-%d %H:%M:%S')   # 03_02 주석: UTC로 바꿔 넘김
        with connection.cursor() as c:
            c.execute(self.SQL, [self.w1.id, utc(self.today), utc(self.today + timedelta(days=1))])
            row = c.fetchone()
        self.assertEqual(row, (10, 5, 2, 1, 1, 1))     # D10 (어제 23:59, worker02 제외 = D11)
        self.assertEqual(row[0], sum(row[1:]))          # 검증식 O01 = O02+…+O06
