# Backend 이미지 — Django 웹 서버와 Celery Worker가 같이 사용 (실행 명령은 compose.yaml에서 다르게 지정)
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# 라이브러리 먼저 설치 (소스만 바뀌면 이 단계는 캐시 재사용)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Backend 소스 복사 (.dockerignore에 있는 .venv, .env, media, db.sqlite3 등은 제외)
COPY . .

EXPOSE 8000
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
