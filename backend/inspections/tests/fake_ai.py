"""
테스트용: Django → AI 서버 호출(requests.post)을 ai-server/mock_main.py 앱(TestClient)으로 연결
- 실제 서버를 켜지 않고 같은 요청·응답으로 시험
- use(이름): 테스트에서 시나리오 고르기. 실제 Mock은 MOCK_SCENARIO 환경 변수 (07 6.2절)
  down = 서버 꺼짐(연결 실패), slow = 시간 초과는 35초 기다리지 않게 바로 예외로 흉내
"""
import sys
from pathlib import Path
from unittest import mock

import requests
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'ai-server'))
import mock_main  # noqa: E402

_client = TestClient(mock_main.app)
_state = {'name': 'ng'}


def use(name):
    """파일 이름에 든 단어로 시나리오를 고름 (테스트 편의용)"""
    _state['name'] = name.lower()
    for s in ('ok', 'unknown', 'invalid'):
        if s in _state['name']:
            mock_main.SCENARIO = s
            return
    mock_main.SCENARIO = 'ng'


def fake_post(url, files=None, data=None, headers=None, timeout=None):
    name = _state['name']
    if 'down' in name:
        raise requests.ConnectionError()
    if 'slow' in name:
        raise requests.Timeout()
    res = _client.post('/predict', files={'image': (files['image'][0], files['image'][1].read())},
                       data=data, headers=headers)
    if 'badbox' in name:
        # [문서-S2-02] 06 V19(범위 밖 bbox)를 만드는 Mock 시나리오가 07 6.2절에 없음 → 테스트에서만 응답을 바꿈
        body = res.json()
        body['detections'][0]['bbox'] = [0, 0, body['image_width'] + 100, body['image_height'] + 100]
        res._content = __import__('json').dumps(body).encode()
    return res


def patch_ai():
    return mock.patch('inspections.ai_client.requests.post', side_effect=fake_post)
