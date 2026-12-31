"""현황 API-22 (06 6.4절 A22). 마트에 직접 넣은 값과 실제 집계로 게시한 값을 모두 확인"""
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from pipeline.models import MartDaily, MartDefectDaily, PipelineRun

from .helpers import WarehouseMixin, user, utc

URL = '/api/dashboard/daily/'
DAY = '2026-12-20'
EMPTY = {'total': None, 'ok': None, 'ng': None, 'unknown': None, 'failed': None, 'ng_rate': None, 'defects': []}


class DashboardTest(WarehouseMixin, TestCase):
    fixtures = ['ai_model_initial', 'device_initial']
    client_class = APIClient

    def setUp(self):
        self.use_warehouse()
        self.client.force_authenticate(user('boss', 'ADMIN'))

    def get(self, day=DAY):
        r = self.client.get(URL, {'date': day})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def success(self, first=DAY, last=DAY, cutoff='2026-12-20T03:00:00', **kw):
        return PipelineRun.objects.create(**{
            'status': 'SUCCESS', 'scope': {'date_from': first, 'date_to': last, 'source_mode': 'LIVE'},
            'cutoff_at': utc(cutoff), 'started_at': utc(cutoff), 'ended_at': utc(cutoff), 'report_path': 'r', **kw})

    def daily(self, run, day, ok, ng, unknown=0):
        MartDaily.objects.create(run=run, inspected_date=day, ok_count=ok, ng_count=ng, unknown_count=unknown)

    def assertError(self, r, status, code):
        self.assertEqual((r.status_code, r.json()['error_code']), (status, code))

    # ------------------------------------------------------------ 정상 조회
    def test_A22_200(self):
        run = self.success('2026-12-14', DAY)
        self.daily(run, DAY, 100, 15, 3)
        self.daily(run, '2026-12-14', 9, 1)
        self.daily(run, '2026-12-13', 0, 5)                                          # 7일 밖
        for label, n in (('insect', 2), ('branch', 21), ('leaf_paper', 2)):
            MartDefectDaily.objects.create(run=run, inspected_date=DAY, class_label=label, box_count=n)
        MartDefectDaily.objects.create(run=run, inspected_date='2026-12-19', class_label='branch', box_count=7)
        self.assertEqual(self.get(), {
            'date': DAY, 'cutoff_at': '2026-12-20T03:00:00Z', 'is_latest': False,
            'total': 118, 'ok': 100, 'ng': 15, 'unknown': 3, 'failed': None, 'ng_rate': 13.0,
            'ng_rate_7d': [{'date': '2026-12-14', 'ng_rate': 10.0}]
                          + [{'date': f'2026-12-{d}', 'ng_rate': None} for d in range(15, 20)]
                          + [{'date': DAY, 'ng_rate': 13.0}],
            'defects': [{'class_label': 'branch', 'box_count': 21}, {'class_label': 'insect', 'box_count': 2},
                        {'class_label': 'leaf_paper', 'box_count': 2}]})

    def test_matches_aggregation(self):
        self.event('2026-12-19T14:59:59')                                            # KST 12-19 23:59:59
        self.event('2026-12-19T15:00:00')                                            # KST 12-20 00:00
        self.event('2026-12-20T01:00:00')
        self.event('2026-12-20T02:00:00', 'NG', ['branch', 'branch', 'leaf_paper'])
        self.event('2026-12-20T03:00:00', 'UNKNOWN', ['insect'])
        self.event('2026-12-20T04:00:00', 'NG', ['branch'], photo=True)              # 사진 검사는 제외
        self.assertEqual(self.get()['total'], None)                                  # 게시 전에는 운영 DB를 세지 않음
        run = self.run_between('2026-12-19', DAY)
        self.assertEqual(run.status, 'SUCCESS')
        d = self.get()
        self.assertEqual([d[k] for k in ('total', 'ok', 'ng', 'unknown', 'ng_rate')], [4, 2, 1, 1, 33.3])
        self.assertEqual([(x['class_label'], x['box_count']) for x in d['defects']],
                         [('branch', 2), ('insect', 1), ('leaf_paper', 1)])
        self.assertEqual(d['ng_rate_7d'][-2:], [{'date': '2026-12-19', 'ng_rate': 0.0}, {'date': DAY, 'ng_rate': 33.3}])
        self.assertEqual(d['cutoff_at'], run.cutoff_at.strftime('%Y-%m-%dT%H:%M:%SZ'))

    def test_default_date_is_kst_today(self):
        with patch.object(timezone, 'now', return_value=utc('2026-12-19T15:00:00')):  # KST 12-20 00:00
            for query in ({}, {'date': ''}):
                self.assertEqual(self.client.get(URL, query).json()['date'], DAY)

    # ------------------------------------------------------------ 값이 없는 날
    def test_no_mart(self):
        d = self.get()
        self.assertEqual({k: d[k] for k in EMPTY}, EMPTY)
        self.assertEqual((d['cutoff_at'], d['is_latest']), (None, False))
        self.assertEqual([x['ng_rate'] for x in d['ng_rate_7d']], [None] * 7)

    def test_empty_day_uses_covering_run(self):
        self.success('2026-12-14', DAY, '2026-12-20T16:00:00')
        self.success('2026-12-21', '2026-12-22', '2026-12-22T16:00:00')              # 기간 밖
        self.success('2026-12-14', DAY, '2026-12-21T16:00:00', status='FAILED', error_code='GOLD_FAILED')
        d = self.get()
        self.assertEqual({k: d[k] for k in EMPTY}, EMPTY)
        self.assertEqual((d['cutoff_at'], d['is_latest']), ('2026-12-20T16:00:00Z', True))

    def test_zero_denominator(self):
        self.daily(self.success(), DAY, 0, 0, 3)
        d = self.get()
        self.assertEqual((d['total'], d['ok'], d['ng'], d['unknown'], d['ng_rate']), (3, 0, 0, 3, None))

    # ------------------------------------------------------------ 최신 여부 (KST 다음 날 0시)
    def test_is_latest_boundary(self):
        run = self.success()
        self.daily(run, DAY, 1, 0)
        for cutoff, expected in (('2026-12-20T14:59:59', False), ('2026-12-20T15:00:00', True)):
            with self.subTest(cutoff):
                PipelineRun.objects.filter(pk=run.pk).update(cutoff_at=utc(cutoff))
                self.assertIs(self.get()['is_latest'], expected)

    # ------------------------------------------------------------ 오류
    def test_A22_400(self):
        for value in ('abc', '20261220', '2026-02-30', '0001-01-01'):
            with self.subTest(value):
                self.assertError(self.client.get(URL, {'date': value}), 400, 'VALIDATION_ERROR')

    def test_A22_403_401(self):
        operator = APIClient()
        operator.force_authenticate(user('worker', 'OPERATOR'))
        self.assertError(operator.get(URL), 403, 'PERMISSION_DENIED')
        self.assertError(APIClient().get(URL), 401, 'TOKEN_INVALID')
