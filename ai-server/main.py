"""
[STEP 5 · 7회차] AI 추론 서버 (FastAPI) — 04 API-13 POST /predict, API-14 GET /health
- 판정(OK/NG)은 하지 않음. 검출 목록만 돌려줌 (07 6.2절 'FastAPI는 추론만', 판정은 Django)
- 서버 시작 때 models/final_best.pt를 한 번만 불러옴. 파일 없으면 /health·/predict 503 (06 V24)
- 테스트: Django 테스트(backend/inspections/tests/fake_ai.py)가 이 앱을 직접 부르고 yolo_detect만 가짜로 바꿈
          실제 모델 확인은 test_model.py (cd ai-server && .venv/bin/python -m unittest -v test_model)
- 실행: cd ai-server && uvicorn main:app --host 127.0.0.1 --port 8001
"""
import io
import os
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, UnidentifiedImageError
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from metrics import STAGE

MODEL_KEY = os.getenv('MODEL_KEY', 'kimchi')
MODEL_VERSION = os.getenv('MODEL_VERSION', 'v1')
SERVICE_KEY = os.getenv('AI_SERVICE_KEY', 'dev-service-key')        # 실제 값은 환경 변수로
WEIGHTS = Path(os.getenv('MODEL_PATH', Path(__file__).parent / 'models' / 'final_best.pt'))
# [문서-S5-01] 모델 파일 위치·imgsz·conf 값이 문서에 없음 (README Q14 미결, 07 6.2절 '교과 7·8 값 그대로')
#              → 교과 8 EXP003(yolo11n, imgsz 1280) 값을 환경 변수 기본값으로 둠. 팀 확정 후 문서에 적기
IMGSZ = int(os.getenv('IMGSZ', '1280'))
CONF = float(os.getenv('CONF', '0.25'))

app = FastAPI(title='Kimchi AI Server')
state = {'model': None}


@app.on_event('startup')
def load_model():
    """서버 시작 때 모델을 한 번만 로딩 (요청마다 로딩하지 않음)"""
    if WEIGHTS.exists():
        from ultralytics import YOLO
        state['model'] = YOLO(str(WEIGHTS))
    else:
        state['model'] = None      # 모델 없음 → /health·/predict 503
    print(f'[ai-server] weights={WEIGHTS} loaded={state["model"] is not None} version={MODEL_VERSION}')


@app.get('/health')
def health():
    if state['model'] is None:
        raise HTTPException(503, 'model not loaded')
    return {'status': 'ok', 'model_key': MODEL_KEY, 'model_version': MODEL_VERSION}


# [12-5] Prometheus 수집 주소 (monitoring/prometheus.yml job 'ai-server')
@app.get('/metrics')
def metrics():
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)



def yolo_detect(img):
    r = state['model'].predict(img, imgsz=IMGSZ, conf=CONF, verbose=False)[0]
    return [{'class_id': int(c), 'confidence': float(s), 'bbox': [float(v) for v in xyxy]}
            for c, s, xyxy in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist())], True


@app.post('/predict')
async def predict(image: UploadFile = File(...), job_id: str = Form(...), request_id: str = Form(...),
                  model_key: str = Form(...), model_version: str = Form(...),
                  x_service_key: str | None = Header(default=None)):
    if x_service_key != SERVICE_KEY:
        raise HTTPException(401, 'invalid service key')
    if state['model'] is None:
        raise HTTPException(503, 'model not loaded')
    if model_key != MODEL_KEY or model_version != MODEL_VERSION:
        raise HTTPException(409, f'model version mismatch: server={MODEL_VERSION}')
    raw = await image.read()
    try:
        img = Image.open(io.BytesIO(raw)).convert('RGB')
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, 'invalid image')
    w, h = img.size
    t0 = time.perf_counter()
    dets, valid = yolo_detect(img)
    ms = (time.perf_counter() - t0) * 1000
    STAGE.labels('ai_pipeline').observe(ms / 1000)                 # [12-5] L06 실제 추론 시간
    print(f'[ai-server] job={job_id[:8]} req={request_id} dets={len(dets)} {ms:.0f}ms')
    return {
        'schema_version': '1', 'job_id': job_id, 'request_id': request_id,
        'model_key': MODEL_KEY, 'model_version': MODEL_VERSION,
        'image_width': w, 'image_height': h, 'input_valid': valid,
        'detections': [{**d, 'bbox': [round(v) for v in d['bbox']]} for d in dets],
        'inference_ms': round(ms, 1),
    }
