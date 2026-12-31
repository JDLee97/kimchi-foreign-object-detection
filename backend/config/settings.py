"""
[STEP 1 · 3회차] Django 설정
startproject가 만든 기본 settings.py에서 바뀐 곳은 '# [STEP 1]' 표시가 붙은 4곳뿐이다.
"""
import os
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

# [DB 교체] backend/.env 값을 환경 변수로 읽음 (.env는 git에 올리지 않음, .env.example 참고)
environ.Env.read_env(BASE_DIR / '.env')

# 개발용 키. 실제 배포 때는 환경 변수로 바꿔야 함 (startproject가 만든 값 그대로 써도 됨)
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-dev-only-change-me')   # [11회차] Docker에서는 .env 값 사용
DEBUG = True
# [12-5] 'django' = Prometheus가 Docker 내부에서 django:8000/metrics로 접속할 때의 Host
ALLOWED_HOSTS = ['localhost', '127.0.0.1', '[::1]', 'django']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',   # [STEP 2] DRF (04 API명세서)
    'rest_framework_simplejwt.token_blacklist',   # [STEP 3] refresh 폐기 (04 1절 로그아웃·회전)
    # [STEP 1] 우리 앱 3개 — 03 테이블명세서 9절 '테이블 → Django 모델 대응'의 앱 이름
    'accounts',
    'inspections',
    'pipeline',
]

MIDDLEWARE = [
    'inspections.metrics.HttpMetricsMiddleware',      # [12-5] L01 검사 접수 건수
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],   # [STEP 4] 화면 템플릿
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'

# [DB 교체] DB_ENGINE=postgresql 이면 PostgreSQL(docker-compose.yml의 db), 아니면 기존 SQLite
if os.getenv('DB_ENGINE', 'sqlite') == 'postgresql':
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('DB_NAME', 'kimchi_db'),
            'USER': os.getenv('DB_USER', 'kimchi_user'),
            'PASSWORD': os.getenv('DB_PASSWORD', ''),
            'HOST': os.getenv('DB_HOST', 'localhost'),
            'PORT': os.getenv('DB_PORT', '5434'),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            # [STEP 1] 03 테이블명세서 8절 'Bronze 읽기에 WAL 모드가 필요한 이유'
            'OPTIONS': {'init_command': 'PRAGMA journal_mode=WAL;'},
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
# [STEP 1] 03 테이블명세서 7절 '시간': UTC 저장(USE_TZ), 화면·당일 계산은 Asia/Seoul
TIME_ZONE = 'Asia/Seoul'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# [STEP 1] 03 테이블명세서 9절: app_user 테이블 = accounts.User
AUTH_USER_MODEL = 'accounts.User'

# [STEP 2 · 4회차] 사진 저장 위치 — 03 테이블명세서 8절 'media/inspections/YYYY/MM/DD/<job_id>.<확장자>'
MEDIA_ROOT = BASE_DIR / 'media'
# 집계 파일 위치 — 02 ERD 6.2절 'warehouse/{bronze,silver,dead_letter,gold}/...'
WAREHOUSE_ROOT = BASE_DIR / 'warehouse'


# [STEP 2 · 4회차] DRF 공통 설정 → [STEP 3 · 5회차] 인증을 JWT로 교체
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    # 04 1.2절: 기본 권한 = 로그인 + ACTIVE 계정. 각 View에도 따로 적음
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
        'accounts.permissions.IsActiveAccount',
    ],
    'EXCEPTION_HANDLER': 'config.exceptions.api_exception_handler',   # 04 1.1절 오류 형식
}

# [STEP 3 · 5회차] JWT — 04 1절: access 15분, refresh 7일·회전·폐기
from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    # 04 1.2절·README Q16: 끔 → 비활성 계정은 401이 아니라 403 ACCOUNT_INACTIVE
    'CHECK_USER_IS_ACTIVE': False,
}
# refresh 쿠키 Secure (04 1절). 로컬 http는 브라우저가 localhost만 예외로 허용
REFRESH_COOKIE_SECURE = True

# [STEP 4 · 6회차] 화면 HTML·CSS·JS 위치 (05 화면설계서)
STATICFILES_DIRS = [BASE_DIR / 'static']

# [STEP 2 · 4회차] AI 서버 주소 — 04 API-13 Django 호출 기준. 실제 AI 서버(ai-server/main.py) 주소
# 키는 환경 변수로 (07 4절 비밀값)
AI_SERVER_URL = os.getenv('AI_SERVER_URL', 'http://127.0.0.1:8001')
AI_SERVICE_KEY = os.getenv('AI_SERVICE_KEY', 'dev-service-key')
AI_TIMEOUT_SECONDS = 30

# [16-03 STEP 6] Windows 카메라 프로그램 인증 키 (camera.key와 같은 값). 비어 있으면 카메라 요청 거부
CAMERA_KEY = os.getenv('CAMERA_KEY', '')

# [비동기] Celery + Redis — AI 추론(API-08·12)을 워커가 처리
# INSPECTION_ASYNC=true 이면 POST는 202(PROCESSING)로 바로 응답, false면 기존 동기(201 + 결과)
INSPECTION_ASYNC = os.getenv('INSPECTION_ASYNC', 'false').lower() == 'true'
CELERY_BROKER_URL = os.getenv('CELERY_BROKER_URL', 'redis://localhost:6381/0')
CELERY_TASK_IGNORE_RESULT = True          # 결과는 DB(inspection_job)에 저장하므로 Celery 결과 저장 안 함
CELERY_TASK_ALWAYS_EAGER = False          # 테스트에서만 True (워커 없이 바로 실행)

# 실시간 검사 (04 API-19): 화면이 프레임을 보내는 간격
LIVE_FRAME_INTERVAL_SECONDS = 5
# 실시간 검사에서 USB 카메라(카메라 프로그램)로 촬영하는 간격
LIVE_CAMERA_INTERVAL_SECONDS = 10
# 실시간 검사 (04 API-17): 이 시간 넘게 결과가 없는 세션은 다음 [시작] 때 종료로 정리
LIVE_SESSION_STALE_SECONDS = 120

# 집계 (04 API-23): 기준 시각 = 실행 시각 - 2분. 30분 넘게 실행 중이면 FAILED(INTERRUPTED)로 정리
PIPELINE_CUTOFF_DELAY_SECONDS = 120
PIPELINE_STALE_SECONDS = 1800

# [구간 로그] 'inspections' 로그를 INFO부터 콘솔에 출력 (django·worker 공통, 목록은 log.md)
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {'plain': {'format': '%(asctime)s %(levelname)s %(message)s'}},
    'handlers': {'console': {'class': 'logging.StreamHandler', 'formatter': 'plain'}},
    'loggers': {'inspections': {'handlers': ['console'], 'level': 'INFO', 'propagate': False}},
}
