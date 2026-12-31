# 조각김치 AI 품질 관리 시스템

## 목차 (Table of Contents)

- [[#1. 프로젝트 소개 및 해결하려는 문제 (Overview and Problem)|1. 프로젝트 소개 및 해결하려는 문제]]
- [[#2. 주요 기능 및 시연 영상 (Key Features and Demo)|2. 주요 기능 및 시연 영상]]
- [[#3. 기술 스택 및 전체 시스템 아키텍처 (Tech Stack and Architecture)|3. 기술 스택 및 전체 시스템 아키텍처]]
- [[#4. 핵심 성능 및 개선 결과 (Performance and Improvements)|4. 핵심 성능 및 개선 결과]]
- [[#5. 팀원별 역할 및 개인 기여도 (Team Roles and Contributions)|5. 팀원별 역할 및 개인 기여도]]
- [[#6. 프로젝트 실행 방법 (How to Run)|6. 프로젝트 실행 방법]]
- [[#7. 상세 산출물 링크 (Documentation and Artifacts)|7. 상세 산출물 링크]]

---

## 1. 프로젝트 소개 및 해결하려는 문제 (Overview and Problem)

- **해결하려는 문제**: 조각김치 제조 공정에서 육안 검사에 의존하는 이물질 선별은 작업자 피로도에 따른 미탐·오판정 편차가 크고, 검사 이력과 판정 근거가 체계적으로 누적되지 않는 한계가 있습니다.
- **프로젝트 목적**: 승인된 작업자가 업로드한 조각김치 사진을 AI 모델로 검사해 `OK`·`NG`·`UNKNOWN`으로 판정·저장하고, 검출 위치(BBox) 시각화·당일 현황 집계·Lakehouse 데이터 정제까지 제공하는 웹 기반 품질 관리 플랫폼을 구축합니다.
- **구현 범위**: **SQLite(WAL 모드)** 기반으로 단일 요청 처리 흐름(추후 비동기 전환 예정) 아래 인증·권한(`FR-C`), 사진 검사·현황(`FR-O`), 회원·권한 관리(`FR-A`), Lakehouse 최소형(`FR-D`)을 구현합니다.

---

## 2. 주요 기능 및 시연 영상 (Key Features and Demo)

| 영역 (Domain) | 기능 ID | 주요 내용 (Summary) | 대상 역할 |
| --- | --- | --- | --- |
| 인증·권한 | `FR-C-01~03` | 회원가입(승인 대기), JWT 로그인·갱신·로그아웃(Refresh 폐기), 역할·소유권 제어 | 공통 |
| 사진 검사 | `FR-O-01~05` | 이미지 검증·업로드, AI 추론·판정·원자적 저장, BBox 시각화, 오류 안내·재검사 | `OPERATOR` |
| 검사 현황 | `FR-O-06` | 작업자 본인 KST 당일 요청·판정·실패·처리 중 건수 집계(`O01`~`O06`) | `OPERATOR` |
| 회원·권한 관리 | `FR-A-01~02` | 회원 목록·상태 필터 조회, 가입 승인·역할 부여, 역할 변경, 비활성화·재활성화 | `ADMIN` |
| Lakehouse 배치 | `FR-D-03~04` | 운영 DB 스냅샷 Bronze(JSONL) 추출, Silver(Parquet) 정제·검증·대사 | `ADMIN` (CLI) |

- **프로젝트 시연 영상**: *(구현·통합 검증 완료 후 YouTube 링크 및 주요 화면 캡처 연결)*

---

## 3. 기술 스택 및 전체 시스템 아키텍처 (Tech Stack and Architecture)

| 구분 (Category) | 기술 스택 (Tech Stack) | 비고 (Note) |
| --- | --- | --- |
| Backend | Python, Django (5.1+), Django REST Framework | `accounts`, `inspections`, `pipeline` 3개 앱 |
| 인증 (Auth) | `djangorestframework-simplejwt` (Token Blacklist) | Access 메모리(15분), Refresh HttpOnly 쿠키(7일) + CSRF |
| Database | SQLite3 (`PRAGMA journal_mode=WAL`) (추후 PostgreSQL 전환 예정) | Django ORM + DB 제약(`CHECK`, `UNIQUE`, `PROTECT`) |
| AI Serving | FastAPI, Uvicorn, Pillow | `127.0.0.1` 내부 전용, `X-Service-Key` 인증 |
| Frontend | Django Template (HTML5), CSS3, Vanilla JS | 공통 `api.js`·`auth.js`, Canvas BBox 렌더링 |
| Data Pipeline | Python, `pandas`, `pyarrow` | `warehouse/` Bronze(JSONL)·Silver(Parquet) |

```mermaid
flowchart LR
    B[브라우저 HTML/JS] -- REST JSON --> D[Django DRF]
    D -- ORM --> S[(SQLite WAL)]
    D -- "POST /predict (내부, 127.0.0.1)" --> F[FastAPI 추론 서버]
    F -- 검출 JSON --> D
    M[학습 완료 모델] --> F
    C[배치 명령 run_lakehouse] -- 읽기 전용 스냅샷 --> S
    C --> L[(warehouse/ Bronze·Silver)]
    C -- 실행 기록 --> S
```

---

## 4. 핵심 성능 및 개선 결과 (Performance and Improvements)

> AI 모델 실험(`08`~`09`) 및 시스템 모니터링·최적화(`10`) 완료 후 정량 수치를 기입합니다.

| 구분 (Category) | 지표 (Metric) | 기준선 (Baseline) | 개선 결과 (Improved) | 근거 문서 |
| --- | --- | --- | --- | --- |
| AI 모델 성능 | Precision / Recall / mAP50 | *(실험 후 기입)* | *(실험 후 기입)* | `09_AI실험및성능개선보고서.md` |
| 현장 품질 | 미탐률 / 추론 시간 (ms) | *(측정 후 기입)* | *(측정 후 기입)* | `09_AI실험및성능개선보고서.md` |
| 시스템 성능 | API 응답시간 / 오류율 | *(측정 후 기입)* | *(측정 후 기입)* | `10_시스템모니터링및최적화보고서.md` |

---

## 5. 팀원별 역할 및 개인 기여도 (Team Roles and Contributions)

| 팀원 (Member) | 담당 영역 (Role) | 주요 구현 및 기여 내용 (Contributions) |
| --- | --- | --- |
| *(팀원 기입)* | Backend / DB 설계 | ERD·테이블 명세, DRF API, JWT 인증·권한, Lakehouse 배치 |
| *(팀원 기입)* | AI 모델 / 서빙 | 데이터셋 구축, YOLO 모델 학습·성능 개선, FastAPI 추론 서버 |
| *(팀원 기입)* | Frontend / 통합 | 화면설계, HTML/CSS/JS 연동, BBox 시각화, 통합 검증 |

---

## 6. 프로젝트 실행 방법 (How to Run)

### 6-1. Docker Compose 실행 (11회차, 권장)

컨테이너 5개: `django`(8000) · `worker`(Celery) · `ai-server`(8001) · `db`(PostgreSQL 16, 호스트 5434) · `redis`(Redis 7.4, 호스트 6381)

```bash
cp .env.example .env              # 비밀값(SECRET_KEY, DB_PASSWORD, AI_SERVICE_KEY) 수정
docker compose config --quiet     # 설정 검사
docker compose build              # kimchi-backend:1.0, kimchi-ai:1.0
docker compose up -d db redis
docker compose run --rm django python manage.py migrate
docker compose run --rm django python manage.py loaddata ai_model_initial.json   # 처음 한 번
docker compose run --rm django python manage.py loaddata device_initial.json     # 처음 한 번 (카메라 1대)
docker compose run --rm django python manage.py create_admin --username admin --name 관리자 --email 이메일 --password '비밀번호'   # 처음 한 번
docker compose up -d
docker compose ps
```

- 브라우저: `http://127.0.0.1:8000`
- 업로드 사진은 `backend/media`에 저장되고 django·worker가 같이 사용
- 모델은 `ai-server/models/final_best.pt`를 컨테이너 `/app/models`에 읽기 전용으로 연결

### 6-2. 가상환경 실행 (기존)

Django 서버와 FastAPI 서버는 별도 가상환경으로 분리하여 실행합니다.

| 환경 변수 (Env Var) | 용도 (Purpose) |
| --- | --- |
| `AI_SERVER_URL` | FastAPI 서버 주소 (예: `http://127.0.0.1:8001`) |
| `AI_SERVICE_KEY` | Django ↔ FastAPI 내부 공유 인증 키 (`X-Service-Key`) |

```bash
# 1) Backend (Django)
cd backend && pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata ai_model_initial.json
python manage.py loaddata device_initial.json
python manage.py create_admin --username admin --name 관리자 --email 이메일 --password '비밀번호'
python manage.py runserver 127.0.0.1:8000

# 2) AI Server (FastAPI)
cd ai-server && pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8001
# 모델 확인: .venv/bin/python -m unittest -v test_model

# 3) Lakehouse 배치 (CLI)
cd backend && python manage.py run_lakehouse --cutoff "2026-12-07T15:00:00Z"
```

### 6-3. 카메라 프로그램 실행 (Windows)

사진 검사와 실시간 검사에서 USB 카메라로 촬영하려면 카메라를 꽂은 Windows PC에서 프로그램을 켭니다. 설치와 실행 방법: [edge16-03-win/README.md](edge16-03-win/README.md)

---

## 7. 상세 산출물 링크 (Documentation and Artifacts)

### Ⅰ. 풀스택 설계 및 개발 산출물 (`01`~`07`)

| 번호 | 산출물 문서 | 핵심 작성 내용 |
| :---: | --- | --- |
| 01 | [01_기능정의서.md](docs/01_기능정의서.md) | 개발 목적 및 범위, 기능 정의 및 기능 ID, 업무 규칙 및 판정 기준 |
| 02 | [02_ERD.md](docs/02_ERD.md) | ERD, Lakehouse, Data Mart 관계 설계 |
| 03 | [03_테이블명세서.md](docs/03_테이블명세서.md) | 데이터 정의, 테이블 명세, KPI 및 데이터 매핑 |
| 04 | [04_API명세서.md](docs/04_API명세서.md) | API 목록 및 상세 명세, 요청·응답, 인증 및 접근 권한 |
| 05 | [05_화면설계서.md](docs/05_화면설계서.md) | Figma 화면 구성, 화면 요소 및 동작, 기능 ID 및 API ID 연결 |
| 06 | [06_실행검증및연결도.md](docs/06_실행검증및연결도.md) | 기능별 코드 파이프라인, 파일·클래스·함수 연결, 실제 실행 및 통합 검증 |
| 07 | [07_공통개발규약.md](docs/07_공통개발규약.md) | 코드 작성, DB 관리, 코드 리뷰 및 실행 검증 규칙 |

### Ⅱ~Ⅲ. AI 모델 개발 및 운영·장비·배포 산출물 (`08`~`12`, 진행 예정)

- `08_AI모델개발계획및설계서.md` · `09_AI실험및성능개선보고서.md`
- `10_시스템모니터링및최적화보고서.md` · `11_EdgeAI및장비연동보고서.md` · `12_서비스배포및운영보고서.md`

### 부록 문서 (`docs/부록/`)

- [00_ID표기규칙및변경이력.md](docs/부록/00_ID표기규칙및변경이력.md) — ID 접두어·명명 규칙, 팀 확인 항목(`Q5`~`Q17`), 기준선 변경 이력
- [01_관리자통계범위및열린논점.md](docs/부록/01_관리자통계범위및열린논점.md) — `01` 연계: 관리자 통계 범위 및 열린 논점
- [03_트랜잭션및DjangoORM구현기준.md](docs/부록/03_트랜잭션및DjangoORM구현기준.md) — `03` 연계: 트랜잭션 경계, SQLite WAL, Django 모델 대응
- [03_Lakehouse상세명세.md](docs/부록/03_Lakehouse상세명세.md) — `03` 연계: Bronze·Silver 저장 구조, 정제 전 검증 규칙, 대사 상세
- [05_화면공통파일및View매핑.md](docs/부록/05_화면공통파일및View매핑.md) — `05` 연계: 공통 템플릿·JS 파일 및 화면별 View·파일 경로
- [06_DB검증샘플데이터및DR체크리스트.md](docs/부록/06_DB검증샘플데이터및DR체크리스트.md) — `06` 연계: 검증 증빙 방법, 샘플 데이터, DB 설계 리뷰 체크리스트
- [07_AI서빙및Mock운영규약.md](docs/부록/07_AI서빙및Mock운영규약.md) — `07` 연계: FastAPI 서빙·Mock 시나리오·가상환경 분리 규약

