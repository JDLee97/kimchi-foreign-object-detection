# 부록 03. 트랜잭션 및 Django ORM 구현 기준 (Transactions and ORM Implementation)

> 원천 문서: [[../03_테이블명세서|03. 테이블명세서]]

## 목차 (Table of Contents)

- [[#1. 트랜잭션 경계 및 SQLite 동시성 (Transactions and Concurrency)|1. 트랜잭션 경계 및 SQLite 동시성]]
- [[#2. Django 모델 대응 및 재정의 규칙 (Django ORM Mapping)|2. Django 모델 대응 및 재정의 규칙]]

---

## 1. 트랜잭션 경계 및 SQLite 동시성 (Transactions and Concurrency)

| 시점 (When) | 단일 트랜잭션 범위 (Scope) | 실패 시 처리 (On Failure) |
| --- | --- | --- |
| 사진 접수 (`FP03`) | 파일 검증·해시 → 최종 이동 → Job INSERT(`PROCESSING`, `started_at`) 후 **즉시 commit** | 파일 이동 후 DB 실패 시 파일 삭제 |
| AI 호출 (`FP04`) | **트랜잭션 밖**에서 FastAPI 호출(`API-13`, timeout 30초) | 실패 시 Job만 `FAILED`로 갱신하는 짧은 트랜잭션 |
| 결과 저장 (`FP04`) | Job `PROCESSING` 재확인 → Event + Detection + Job `SUCCESS` | 전체 롤백 후 Job `FAILED`(`SAVE_FAILED`) |
| 회원 승인 (`FP01`) | `account_status`, `is_active`, `role`, `approved_by/at` 동시 갱신 | 전체 롤백 |
| Bronze 추출 (`FP20`) | 4개 원천 읽기 + 대사 기준값 계산을 **단일 읽기 트랜잭션**으로 실행 (SQLite WAL) | 실행 `FAILED`, 쓰던 파일은 해당 `run_id` 경로에만 잔류 |

| SQLite 필수 설정 | 적용 내용 (Detail) |
| --- | --- |
| WAL 모드 | `DATABASES["default"]["OPTIONS"] = {"init_command": "PRAGMA journal_mode=WAL;"}` (`06` `D14` 검증) |
| 잠금 방지 | `ATOMIC_REQUESTS` 미사용(FastAPI 대기 중 `database is locked` 방지), `select_for_update()` 미사용(SQLite 미지원) |

---

## 2. Django 모델 대응 및 재정의 규칙 (Django ORM Mapping)

| 테이블 (Table) | 앱 (App) | 모델 클래스 (Model) | 핵심 설정 (Key Config) |
| --- | --- | --- | --- |
| `app_user` | `accounts` | `User(AbstractUser)` | `AUTH_USER_MODEL="accounts.User"`, `db_table="app_user"`, `is_active=BooleanField(default=False)`, `email=EmailField(null=True, blank=True)`, `date_joined=None` |
| `ai_model` | `inspections` | `AiModel` | `db_table="ai_model"` |
| `inspection_job` | `inspections` | `InspectionJob` | `db_table="inspection_job"`, `id=UUIDField(primary_key=True, default=uuid.uuid4)` |
| `inference_event` | `inspections` | `InferenceEvent` | `db_table="inference_event"`, `job=OneToOneField(..., on_delete=PROTECT)` |
| `detection_result` | `inspections` | `DetectionResult` | `db_table="detection_result"`, `event=ForeignKey(..., related_name="detections")` |
| `pipeline_run` | `pipeline` | `PipelineRun` | `db_table="pipeline_run"` |

| 구현 항목 (Item) | 규칙 (Rule) |
| --- | --- |
| FK 필드명 | 컬럼명에서 `_id`를 뺀 이름(`user`, `ai_model`, `job`, `event`, `retry_of_job`, `approved_by`)으로 선언 |
| 제약·자료형 | 허용값=`TextChoices`+`CheckConstraint(condition=Q(...))`, `UK`=`UniqueConstraint`, `FK`=`PROTECT`, `TEXT(JSON)`=`JSONField`, `CHAR(32)`=`UUIDField`, `REAL`=`FloatField` |
| 초기 모델 fixture | `loaddata`는 `auto_now_add`를 건너뛰므로 `ai_model_initial.json`에 `created_at`을 직접 명시 |
