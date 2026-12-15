"""
[STEP 5 · 7회차] 실제 AI 서버(ai-server/main.py) 단독 확인 = 06 V24, API-13 오류
- 모델 파일(final_best.pt)이 없어도 돌아가는 것만 시험. V25(실제 추론)는 모델 파일이 있어야 함 → 가이드 5-4
"""
import sys
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase
from fastapi.testclient import TestClient

from .helpers import img

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'ai-server'))
import main as ai_main  # noqa: E402

KEY = {'X-Service-Key': 'dev-service-key'}
FORM = {'job_id': 'j', 'request_id': 'r', 'model_key': 'kimchi', 'model_version': 'v1'}


class RealServerWithoutModelTest(SimpleTestCase):
    def setUp(self):
        p = mock.patch.object(ai_main, 'WEIGHTS', Path('/no/such/final_best.pt'))
        p.start(); self.addCleanup(p.stop)
        self.ai = TestClient(ai_main.app)
        self.ai.__enter__(); self.addCleanup(self.ai.__exit__, None, None, None)

    # V24 모델 파일 없음 → /health 503
    def test_V24_no_model_503(self):
        self.assertEqual(self.ai.get('/health').status_code, 503)

    # API-13: 키 없음 401, 모델 없음 503
    def test_predict_errors(self):
        f = {'image': ('a.jpg', img().read())}
        self.assertEqual(self.ai.post('/predict', files=f, data=FORM).status_code, 401)
        f = {'image': ('a.jpg', img().read())}
        self.assertEqual(self.ai.post('/predict', files=f, data=FORM, headers=KEY).status_code, 503)
