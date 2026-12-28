# AI 서버 자동 검사: 켜졌는지(/health) + 추론이 되는지(/predict)
# 사용법: python3 ci/probe.py 28001
import json
import os
import struct
import sys
import time
import urllib.request
import uuid
import zlib

PORT = sys.argv[1] if len(sys.argv) > 1 else '8001'
BASE = f'http://127.0.0.1:{PORT}'
KEY = os.getenv('AI_SERVICE_KEY', 'ci-test-key')


def make_png(w=640, h=480):
    # 테스트용 단색 사진 만들기 (실제 김치 사진은 GitHub에 안 올림)
    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data)))
    raw = (b'\x00' + bytes((120, 160, 90)) * w) * h
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def wait_health():
    # 모델 로딩이 끝날 때까지 최대 2분 정도 기다림
    for _ in range(60):
        try:
            with urllib.request.urlopen(BASE + '/health', timeout=5) as r:
                return json.load(r)
        except OSError:
            time.sleep(2)
    raise RuntimeError('서버가 준비되지 않음')


def predict(info):
    # Django가 보내는 것과 같은 형식으로 사진 1장 전송
    fields = {'job_id': 'ci-test', 'request_id': 'ci-test',
              'model_key': info['model_key'], 'model_version': info['model_version']}
    b = uuid.uuid4().hex
    body = b''
    for name, value in fields.items():
        body += (f'--{b}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
                 f'{value}\r\n').encode()
    body += (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="test.png"\r\n'
             'Content-Type: image/png\r\n\r\n').encode()
    body += make_png() + f'\r\n--{b}--\r\n'.encode()
    req = urllib.request.Request(BASE + '/predict', data=body, headers={
        'Content-Type': f'multipart/form-data; boundary={b}', 'X-Service-Key': KEY})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


try:
    info = wait_health()
    print('[통과] /health', info)
    result = predict(info)
    if not isinstance(result.get('detections'), list) or 'inference_ms' not in result:
        raise RuntimeError(f'응답 항목 누락: {result}')
    print(f'[통과] /predict 검출 {len(result["detections"])}개, {result["inference_ms"]}ms')
except Exception as e:
    print('[실패]', e)
    sys.exit(1)