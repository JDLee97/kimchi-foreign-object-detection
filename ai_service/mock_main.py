"""
[STEP 2 · 4회차] Mock AI 서버 (FastAPI) — 07 6.2절 'Mock 위치 (제안): ai-server/mock_main.py'
- /predict, /health 요청·응답 모양은 실제 서버(04 API-13·14)와 같음
- 시나리오는 켤 때 환경 변수 MOCK_SCENARIO로 고름 (07 6.2절): ok, ng, unknown, invalid, slow
- 실행: cd ai-server && MOCK_SCENARIO=ng uvicorn mock_main:app --host 127.0.0.1 --port 8001
"""
import io
import os
import time

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

MODEL_KEY = os.getenv('MODEL_KEY', 'kimchi')
MODEL_VERSION = os.getenv('MODEL_VERSION', 'v1')
SERVICE_KEY = os.getenv('AI_SERVICE_KEY', 'dev-service-key')     # 04 1.2절 내부 서비스 키 (제안)
# [문서-S2-01] MOCK_SCENARIO를 안 주고 켰을 때 기본값이 문서에 없음 → ng로 둠
SCENARIO = os.getenv('MOCK_SCENARIO', 'ng')

app = FastAPI(title='Kimchi Mock AI Server')


@app.get('/health')                                  # 04 API-14
def health():
    return {'status': 'ok', 'model_key': MODEL_KEY, 'model_version': MODEL_VERSION}


def detect(w, h):
    box = [round(w * .1), round(h * .1), round(w * .4), round(h * .5)]
    if SCENARIO == 'slow':
        time.sleep(35)                               # Django timeout 30초(04 API-13)를 넘김
    if SCENARIO == 'ok':
        return [], True
    if SCENARIO == 'invalid':
        return [], False
    conf = 0.3 if SCENARIO == 'unknown' else 0.8     # 06 V14: NG 0.8, UNKNOWN 0.3
    return [{'class_id': 3, 'confidence': conf, 'bbox': box}], True


@app.post('/predict')                                # 04 API-13
async def predict(image: UploadFile = File(...), job_id: str = Form(...), request_id: str = Form(...),
                  model_key: str = Form(...), model_version: str = Form(...),
                  x_service_key: str | None = Header(default=None)):
    if x_service_key != SERVICE_KEY:
        raise HTTPException(401, 'invalid service key')
    if model_key != MODEL_KEY or model_version != MODEL_VERSION:
        raise HTTPException(409, f'model version mismatch: server={MODEL_VERSION}')
    try:
        img = Image.open(io.BytesIO(await image.read()))
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, 'invalid image')
    w, h = img.size
    dets, valid = detect(w, h)
    return {
        'schema_version': '1', 'job_id': job_id, 'request_id': request_id,
        'model_key': MODEL_KEY, 'model_version': MODEL_VERSION,
        'image_width': w, 'image_height': h, 'input_valid': valid,
        'detections': dets, 'inference_ms': 30,
    }
