"""AI 모델 조회 API-27·28 (06 A27, A28)"""
from datetime import timedelta, timezone as dt_tz

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from inspections.models import AiModel
from pipeline.tests.helpers import WarehouseMixin, user

URL = '/api/models/'
DIST = '/api/models/distribution/'


class ModelApiTest(WarehouseMixin, TestCase):
    fixtures = ['ai_model_initial', 'device_initial']
    client_class = APIClient

    def setUp(self):
        self.now = timezone.now()
        self.today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)      # KST 0시
        self.v1 = AiModel.objects.get(pk=1)
        self.client.force_authenticate(user('boss', 'ADMIN'))

    def model(self, version, applied_at=None):
        return AiModel.objects.create(
            model_key='kimchi', model_version=version, artifact_ref='secret/path.pt', class_map={},
            rule_version='r2', model_config={}, applied_at=applied_at, training_info={'dataset': version})

    def at(self, moment, *args, **kw):
        return self.event(moment.astimezone(dt_tz.utc).replace(tzinfo=None).isoformat(), *args, **kw)

    # ------------------------------------------------------------ API-27
    def test_A27_200(self):
        self.model('v0', self.now - timedelta(days=9))
        self.model('v0.5', self.now - timedelta(days=5))
        self.model('v2')
        for photo in (False, False, True):                                           # 사진 검사는 세지 않음
            self.at(self.now, photo=photo)
        r = self.client.get(URL)
        self.assertEqual([(m['model_version'], m['state'], m['inspection_count']) for m in r.data['results']],
                         [('v1', 'ACTIVE', 2), ('v0.5', 'PREVIOUS', 0), ('v0', 'PREVIOUS', 0), ('v2', 'CANDIDATE', 0)])
        self.assertEqual(set(r.data['results'][0]), {'id', 'model_key', 'model_version', 'state', 'training_info',
                                                     'inspection_count', 'applied_at'})
        self.assertRegex(r.data['results'][1]['applied_at'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertIsNone(r.data['results'][3]['applied_at'])

    def test_A27_query_count(self):
        for n in range(5):
            self.model(f'x{n}')
        with self.assertNumQueries(1):                                               # 모델마다 세지 않음
            self.client.get(URL)

    def test_permissions(self):
        operator = APIClient()
        operator.force_authenticate(user('worker', 'OPERATOR'))
        for url in (URL, DIST):
            with self.subTest(url):
                r = operator.get(url)                                                # A27-403
                self.assertEqual((r.status_code, r.data['error_code']), (403, 'PERMISSION_DENIED'))
                r = APIClient().get(url)
                self.assertEqual((r.status_code, r.data['error_code']), (401, 'TOKEN_INVALID'))

    # ------------------------------------------------------------ API-28
    def test_A28_200(self):
        self.model('v3')                                                             # 검사 0건 → 결과에 없음
        for decision in ('OK', 'OK', 'NG', 'UNKNOWN', 'OK', 'OK'):
            self.at(self.now, decision)
        self.at(self.now, 'UNKNOWN', photo=True)
        self.at(self.now, 'NG', model=self.model('v2'))
        r = self.client.get(DIST)
        self.assertEqual((r.status_code, r.data), (200, {'days': 30, 'results': [
            {'model_version': 'v1', 'total': 6, 'ok': 4, 'ng': 1, 'unknown': 1, 'failed': None, 'unknown_rate': 16.7},
            {'model_version': 'v2', 'total': 1, 'ok': 0, 'ng': 1, 'unknown': 0, 'failed': None, 'unknown_rate': 0.0}]}))

    def test_A28_kst_days(self):
        self.at(self.today)                                                          # 오늘 KST 0시
        self.at(self.today - timedelta(seconds=1))                                   # 어제 23:59:59
        self.at(self.today - timedelta(days=1, seconds=1))                           # 그제
        for days, total in ((1, 1), (2, 2), (3, 3)):
            with self.subTest(days):
                self.assertEqual(self.client.get(f'{DIST}?days={days}').data['results'][0]['total'], total)

    def test_A28_empty(self):
        self.assertEqual(self.client.get(f'{DIST}?days=7').data, {'days': 7, 'results': []})

    def test_A28_400(self):
        for days in ('abc', '0', '-1', '366', '1.5'):
            with self.subTest(days):
                r = self.client.get(f'{DIST}?days={days}')
                self.assertEqual((r.status_code, r.data['error_code']), (400, 'VALIDATION_ERROR'))
        self.assertEqual(self.client.get(f'{DIST}?days=365').status_code, 200)
