"""
테스트용: Django → AI 서버 호출(requests.post)을 실제 ai-server/main.py 앱(TestClient)으로 연결
- 서버를 켜지 않고, main.py의 /predict 코드(서비스 키·버전 확인·사진 읽기·응답 모양)를 그대로 거침
- YOLO 모델 부분(main.yolo_detect)만 가짜로 바꿈 → 모델 파일·GPU 없이 결과를 정해서 시험
- use(이름): 파일 이름에 든 단어로 시나리오를 고름
  ok = 검출 없음, ng = class 3 / 0.8, unknown = class 3 / 0.3, invalid = 입력 부적합,
  down = 서버 꺼짐(연결 실패), slow = 시간 초과, badbox = 사진 밖 bbox
"""
import json
import sys
from pathlib import Path
from unittest import mock

import requests
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'ai-server'))
import main as ai_main  # noqa: E402

# with 문 없이 만들면 startup(모델 로딩)이 실행되지 않음 → ultralytics 없이도 동작
_client = TestClient(ai_main.app)
_state = {'name': 'ng'}


def use(name):
    """파일 이름에 든 단어로 시나리오를 고름 (테스트 편의용)"""
    _state['name'] = name.lower()


def _scenario():
    name = _state['name']
    for s in ('ok', 'unknown', 'invalid'):
        if s in name:
            return s
    return 'ng'


def fake_detect(img):
    """main.yolo_detect 대신 쓰는 가짜 모델: (검출 목록, input_valid)"""
    s = _scenario()
    w, h = img.size
    box = [w * .1, h * .1, w * .4, h * .5]
    if s == 'ok':
        return [], True
    if s == 'invalid':
        return [], False
    conf = 0.3 if s == 'unknown' else 0.8              # 06 V14: NG 0.8, UNKNOWN 0.3
    return [{'class_id': 3, 'confidence': conf, 'bbox': box}], True


def fake_post(url, files=None, data=None, headers=None, timeout=None):
    name = _state['name']
    if 'down' in name:
        raise requests.ConnectionError()
    if 'slow' in name:
        raise requests.Timeout()
    res = _client.post('/predict', files={'image': (files['image'][0], files['image'][1].read())},
                       data=data, headers=headers)
    if 'badbox' in name:
        # 06 V19(범위 밖 bbox): 모델이 이런 값을 주는 경우를 응답만 바꿔서 흉내
        body = res.json()
        body['detections'][0]['bbox'] = [0, 0, body['image_width'] + 100, body['image_height'] + 100]
        res._content = json.dumps(body).encode()
    return res


class _Patch:
    """requests.post → main.py, main.yolo_detect → fake_detect, 모델은 '불러온 상태'로"""
    def __init__(self):
        self._ps = [
            mock.patch('inspections.ai_client.requests.post', side_effect=fake_post),
            mock.patch.object(ai_main, 'yolo_detect', side_effect=fake_detect),
            mock.patch.dict(ai_main.state, {'model': object()}),
        ]

    def start(self):
        for p in self._ps:
            p.start()
        use('ng')

    def stop(self):
        for p in reversed(self._ps):
            p.stop()


def patch_ai():
    return _Patch()
