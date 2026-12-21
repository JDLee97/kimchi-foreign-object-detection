# AI 이미지 — FastAPI + YOLO11 (CPU 추론)
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# OpenCV(ultralytics가 사용)에 필요한 시스템 라이브러리
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# PyTorch는 CPU 버전을 먼저 설치 (기본 설치는 GPU용이라 수 GB) → 그다음 requirements
RUN pip install --no-cache-dir torch==2.15.0 torchvision --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 소스 복사 (모델 파일은 compose.yaml에서 /app/models 로 연결)
COPY . .

EXPOSE 8001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
