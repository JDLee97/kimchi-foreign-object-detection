"""
[V25] 실제 AI 서버(ai-server/main.py + 실제 모델) 연결 확인
- 실행 중인 AI 서버에 진짜로 요청함 (가짜 없음). REAL_AI_URL이 없으면 전부 건너뜀
- 실행 예 (AI 서버를 먼저 켠 뒤):
    REAL_AI_URL=http://127.0.0.1:8001 python manage.py test inspections.tests.test_step7_real_ai
    REAL_AI_IMAGE=/경로/김치사진.jpg 를 주면 그 사진으로 시험 (없으면 단색 시험 사진)
"""
import os
import unittest
from pathlib import Path

import requests
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from inspections import services
from inspections.models import AiModel, DetectionResult, InspectionJob

from .helpers import TMP_MEDIA, img, operator

REAL_AI_URL = os.getenv('REAL_AI_URL', '')
REAL_AI_IMAGE = os.getenv('REAL_AI_IMAGE', '')


def sample():
    if REAL_AI_IMAGE and Path(REAL_AI_IMAGE).exists():
        return SimpleUploadedFile(Path(REAL_AI_IMAGE).name, Path(REAL_AI_IMAGE).read_bytes(),
                                  content_type='image/jpeg')
    return img('real.jpg')


@unittest.skipUnless(REAL_AI_URL, 'REAL_AI_URL 없음 → 실제 AI 서버 시험 건너뜀')
@override_settings(MEDIA_ROOT=TMP_MEDIA, INSPECTION_ASYNC=False, AI_SERVER_URL=REAL_AI_URL)
class RealAiServerTest(APITestCase):
    fixtures = ['ai_model_initial']

    def setUp(self):
        self.model = AiModel.objects.get(is_active=True)

    # API-14: 모델이 실제로 불러와졌고, 버전이 DB ai_model과 같음
    def test_health_matches_active_model(self):
        r = requests.get(REAL_AI_URL + '/health', timeout=5)
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        self.assertEqual((body['model_key'], body['model_version']),
                         (self.model.model_key, self.model.model_version))

    # API-13: 실제 응답이 Django 응답 검증(class_id·bbox·confidence·버전)을 통과
    def test_predict_passes_django_validation(self):
        from django.conf import settings
        f = sample()
        r = requests.post(REAL_AI_URL + '/predict',
                          files={'image': (f.name, f.read())},
                          data={'job_id': 'real-test', 'request_id': 'real-test',
                                'model_key': self.model.model_key,
                                'model_version': self.model.model_version},
                          headers={'X-Service-Key': settings.AI_SERVICE_KEY}, timeout=60)
        self.assertEqual(r.status_code, 200, r.text)
        services.validate_ai_response(r.json(), InspectionJob(), self.model)   # 실패하면 예외

    # V25: 화면과 같은 API로 사진 검사 → 실제 추론 → 판정·저장까지
    def test_end_to_end_inspection(self):
        self.client.force_authenticate(operator())
        r = self.client.post('/api/inspections/', {'image': sample(), 'request_id': 'real-e2e'},
                             format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['status'], 'SUCCESS')
        self.assertIn(r.data['result']['final_decision'], ('OK', 'NG', 'UNKNOWN'))
        self.assertEqual(DetectionResult.objects.count(), r.data['result']['detection_count'])
