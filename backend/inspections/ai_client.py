"""
AI 서버 호출 담당 (API-13). services.py는 call_ai()만 부른다.
AI 서버(ai-server/main.py)에 HTTP 요청. 테스트에서는 tests/fake_ai.py가 모델 부분만 가짜로 바꿈
04 API-13 'Django 호출 기준': timeout 30초, 자동 재시도 없음, X-Service-Key 헤더
"""
import logging

import requests
from django.conf import settings

log = logging.getLogger('inspections')


class AiUnavailable(Exception):
    pass


class AiTimeout(Exception):
    pass


class AiResponseInvalid(Exception):
    pass


def call_ai(image_path, job, model):
    log.info('AI 요청 시작 job=%s', job.id)
    try:
        with open(image_path, 'rb') as f:
            res = requests.post(
                settings.AI_SERVER_URL + '/predict',
                files={'image': (image_path.name, f)},
                data={'job_id': str(job.id), 'request_id': job.request_id,
                      'model_key': model.model_key, 'model_version': model.model_version},
                headers={'X-Service-Key': settings.AI_SERVICE_KEY},
                timeout=settings.AI_TIMEOUT_SECONDS,
            )
    except requests.Timeout:
        raise AiTimeout()
    except requests.ConnectionError:
        raise AiUnavailable()
    log.info('AI 응답 job=%s status=%s', job.id, res.status_code)
    if res.status_code == 503:
        raise AiUnavailable()
    if res.status_code != 200:              # 400·401·409 등 → 응답 오류 (04 1.1절 표)
        raise AiResponseInvalid(f'HTTP {res.status_code}')
    try:
        return res.json()
    except ValueError:
        raise AiResponseInvalid('JSON 아님')
