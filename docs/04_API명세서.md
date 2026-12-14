# 04. API 명세서 (API Specification)

## 목차 (Table of Contents)

- [[#1. API 목록 및 상세 명세 (API List and Details)|1. API 목록 및 상세 명세]]
  - [[#1.1 API 전체 목록 (API Master List)|1.1 API 전체 목록]]
  - [[#1.2 인증 API 상세 (API-01~05)|1.2 인증 API 상세 (API-01~05)]]
  - [[#1.3 회원·권한 관리 API 상세 (API-06~07)|1.3 회원·권한 관리 API 상세 (API-06~07)]]
  - [[#1.4 사진 검사·현황·내부 AI API 상세 (API-08~15)|1.4 사진 검사·현황·내부 AI API 상세 (API-08~15)]]
- [[#2. 요청·응답 규격 (Request and Response Standards)|2. 요청·응답 규격]]
  - [[#2.1 공통 통신 및 오류 응답 규격 (Common Format and Errors)|2.1 공통 통신 및 오류 응답 규격]]
  - [[#2.2 AI 검사 실패 응답 분기 (AI Failure Responses)|2.2 AI 검사 실패 응답 분기]]
- [[#3. 인증 및 접근 권한 (Authentication and Authorization)|3. 인증 및 접근 권한]]

---

## 1. API 목록 및 상세 명세 (API List and Details)

### 1.1 API 전체 목록 (API Master List)

> 표기: 테이블 접근 `C`(생성)·`R`(조회)·`U`(갱신). `U*`는 조회 직전 끊긴 Job 정리(`fail_stale_jobs`) 수행.

| API ID | Method & 경로 (Endpoint) | 화면 (`05`) / 기능 (`01`) | 권한 클래스 / 소유권 (Permission) | 대상 테이블 (`03`) |
| --- | --- | --- | --- | --- |
| `API-01` | `POST /api/auth/register/` | `S02` / `FR-C-01` | `AllowAny` | `app_user`(C, R) |
| `API-02` | `GET /api/auth/username-check/` | `S02` / `FR-C-01` | `AllowAny` | `app_user`(R) |
| `API-03` | `POST /api/auth/login/` | `S01` / `FR-C-02` | `AllowAny` | `app_user`(R) |
| `API-04` | `POST /api/auth/refresh/` | 전체 / `FR-C-02,03` | `AllowAny` + `refresh` 쿠키 + CSRF | `app_user`(R), `token_blacklist` |
| `API-05` | `POST /api/auth/logout/` | 헤더 / `FR-C-02` | `AllowAny` + `refresh` 쿠키 + CSRF | `token_blacklist`(C), `app_user`(U: `logout_time`) |
| `API-06` | `GET /api/users/` | `S04` / `FR-A-01` | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` | `app_user`(R) |
| `API-07` | `PATCH /api/users/{id}/` | `S04` / `FR-A-01,02` | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` | `app_user`(R, U) |
| `API-08` | `POST /api/inspections/` | `S03` / `FR-O-01,02` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `ai_model`(R), `device`(R), `job`(C/R/U), `event`(C), `detection`(C) |
| `API-09` | `GET /api/inspections/{id}/` | `S03` / `FR-O-02,03,05` | `IsOperator` + **소유자** (타인 `404`) | `job`(R/U*), `event`(R), `detection`(R) |
| `API-10` | `GET /api/inspections/current/` | `S03` / `FR-O-02` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `job`(R/U*), `event`(R), `detection`(R) |
| `API-11` | `GET /api/inspections/today/` | `S06` / `FR-O-06` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `job`(R/U*), `event`(R) |
| `API-12` | `POST /api/inspections/{id}/retry/` | `S03` / `FR-O-05` | `IsOperator` + **소유자** (타인 `404`) | `ai_model`(R), `device`(R), `job`(C/R/U), `event`(C), `detection`(C) |
| `API-13` | `POST /predict` | 내부 / `FR-O-02,04` | `127.0.0.1` + `X-Service-Key` | FastAPI 추론 전용 (DB 미접근) |
| `API-14` | `GET /health` | 내부 / `FR-O-02` | `127.0.0.1` | FastAPI 상태 확인 |
| `API-15` | `GET /api/inspections/{id}/image/` | `S03` / `FR-O-03` | `IsOperator` + **소유자** (타인 `404`) | `job`(R), `media/` 바이너리 |

### 1.2 인증 API 상세 (API-01~05)

#### API-01 회원가입 — POST /api/auth/register/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S02` (회원가입) · `FR-C-01` ([가입하기] 클릭) |
| Method / URL | `POST /api/auth/register/` |
| 권한 | `AllowAny` |
| Request | `{"username", "password", "password_confirm", "name", "phone", "email"}` |
| 처리 순서 | ① 형식·비밀번호 일치 검증 → ② 아이디 중복 재검사 → ③ 비밀번호 해시 저장 → ④ `PENDING`·`role=NULL`·`is_active=false` 생성 *(요청 `role` 무시)* |
| 저장 모델 | `accounts.User` (`app_user`) |
| Response | `{"id": 12, "username": "worker01", "account_status": "PENDING"}` |
| 성공 / 실패 | 성공 `201` / 실패 `400` 입력 오류, `409 USERNAME_TAKEN` |
| 검증 | `V01` 정상 가입 `201`·`PENDING`, `V02` 중복 아이디 `409`·행 미생성 |

#### API-02 아이디 중복 확인 — GET /api/auth/username-check/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S02` (회원가입) · `FR-C-01` ([중복 확인] 클릭) |
| Method / URL | `GET /api/auth/username-check/?username={id}` |
| 권한 | `AllowAny` |
| Request | 쿼리 `username` |
| 처리 순서 | ① 아이디 형식 검증(4~30자) → ② `app_user` 존재 여부 조회 *(최종 차단은 `API-01` + DB `UNIQUE`)* |
| 읽을 모델 | `accounts.User` (`app_user`) |
| Response | `{"username": "worker01", "available": true}` |
| 성공 / 실패 | 성공 `200` / 실패 `400` 형식 오류 |
| 검증 | 기존 아이디 `available: false` / 직후 타인 선점 시 `API-01`에서 `409` 차단 |

#### API-03 로그인 — POST /api/auth/login/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S01` (로그인) · `FR-C-02` ([로그인] 클릭) |
| Method / URL | `POST /api/auth/login/` |
| 권한 | `AllowAny` |
| Request | `{"username", "password"}` |
| 처리 순서 | ① 아이디 조회 → ② `check_password` 확인 → ③ `account_status`·`role` 확인 → ④ Simple JWT 발급 + `refresh` HttpOnly 쿠키 설정 *(`403`은 비밀번호 일치 시에만 반환)* |
| 읽을 모델 | `accounts.User` (`app_user`) |
| Response | `{"access": "…", "expires_in": 900, "user": {"id": 12, "username": "worker01", "name": "김작업", "role": "OPERATOR"}}` + `Set-Cookie: refresh=…` |
| 성공 / 실패 | 성공 `200` / 실패 `400`, `401 INVALID_CREDENTIALS`, `403 ACCOUNT_PENDING`·`ACCOUNT_INACTIVE` |
| 검증 | `V03` 미승인 `403`, `V05` 승인 계정 `200`·`S03` 이동·`HttpOnly` 쿠키, `V31` `create_admin` 계정 `S04` 이동 |

#### API-04 토큰 갱신 — POST /api/auth/refresh/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | 전체 로그인 후 화면 · `FR-C-02`, `FR-C-03` (`bootAuth` 진입, `401` 수신 시 1회) |
| Method / URL | `POST /api/auth/refresh/` |
| 권한 | `AllowAny` + `refresh` 쿠키 + `X-CSRFToken` |
| Request | 본문 없음 (`refresh` 쿠키 자동 전송, `X-CSRFToken` 헤더) |
| 처리 순서 | ① `refresh` 쿠키 검증 → ② 블랙리스트 확인 → ③ 계정 `ACTIVE` 재확인 → ④ 새 `access` 발급 + `refresh` 회전(이전 토큰 폐기) |
| 읽을·저장 모델 | `accounts.User` (`app_user`), Simple JWT `token_blacklist` |
| Response | `API-03`과 동일 형식 + 새 `Set-Cookie: refresh=…` |
| 성공 / 실패 | 성공 `200` / 실패 `401 TOKEN_INVALID`, `403 ACCOUNT_INACTIVE` |
| 검증 | `V06` 로그아웃된 `refresh` 재사용 `401`, 비활성 계정 `403` |

#### API-05 로그아웃 — POST /api/auth/logout/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | 공통 헤더 · `FR-C-02` ([로그아웃] 클릭) |
| Method / URL | `POST /api/auth/logout/` |
| 권한 | `AllowAny` + `refresh` 쿠키 + `X-CSRFToken` |
| Request | 본문 없음 (`refresh` 쿠키 자동 전송, `X-CSRFToken` 헤더) |
| 처리 순서 | ① `refresh` 토큰에서 사용자 확인 → ② `refresh` 블랙리스트 등록 → ③ 해당 사용자의 `app_user.logout_time`을 현재 시각(UTC)으로 갱신 → ④ `refresh` 쿠키 삭제 *(토큰이 이미 폐기·만료되어 사용자를 알 수 없으면 ③ 생략)* |
| 저장 모델 | Simple JWT `token_blacklist`, `accounts.User` (`app_user.logout_time`) |
| Response | 본문 없음 *(이미 폐기된 토큰도 `204` 반환)* |
| 성공 / 실패 | 성공 `204` / 실패 - |
| 검증 | `V06` 로그아웃 직후 `API-04` 호출 시 `401`, `app_user.logout_time` 갱신 확인 |

### 1.3 회원·권한 관리 API 상세 (API-06~07)

#### API-06 회원 목록 — GET /api/users/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S04` (회원 및 권한 관리) · `FR-A-01` (화면 진입, [조회] 클릭) |
| Method / URL | `GET /api/users/?status={PENDING\|ACTIVE\|INACTIVE\|ALL}` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` |
| Request | 쿼리 `status` (기본 `PENDING`) |
| 처리 순서 | ① 관리자 권한 확인 → ② 상태 필터 적용 → ③ `created_at` 내림차순 조회 (`password` 제외) |
| 읽을 모델 | `accounts.User` (`app_user`) |
| Response | `{"count": 1, "results": [{"id": 12, "username": "worker01", "name": "김작업", "phone": null, "email": "a@b.c", "created_at": "…", "account_status": "PENDING", "role": null}]}` |
| 성공 / 실패 | 성공 `200` / 실패 `400`, `401`, `403` |
| 검증 | `V07` `OPERATOR` 토큰 호출 시 `403`, 응답에 `password` 미포함 |

#### API-07 승인·역할·비활성화 — PATCH /api/users/{id}/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S04` (회원 및 권한 관리) · `FR-A-01`, `FR-A-02` (확인 영역 [저장] 클릭) |
| Method / URL | `PATCH /api/users/{id}/` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` |
| Request | 아래 시나리오별 JSON 본문 참조 |
| 처리 순서 | ① 상태 전이·자기 계정 변경 여부 검증 → ② `app_user` 갱신 (`account_status`·`role`, `is_active` 동기화) |
| 저장 모델 | `accounts.User` (`app_user`) |
| Response | `API-06`의 단일 항목과 동일 형식 |
| 성공 / 실패 | 성공 `200` / 실패 `400`(역할 없는 승인·불가 전이), `401`, `403`, `404`, `409 SELF_CHANGE_FORBIDDEN` |
| 검증 | `V04` 승인 후 로그인 성공, `V08` 비활성화 후 즉시 `403`, `V30` 역할 변경 및 자기 변경 `409` |

| 동작 (Action) | 허용 상태 | Request JSON | DB 갱신 (`app_user`) |
| --- | :---: | --- | --- |
| 가입 승인 | `PENDING` | `{"account_status": "ACTIVE", "role": "OPERATOR"}` | `account_status`, `is_active=True`, `role` |
| 역할 변경 | `ACTIVE` | `{"role": "QUALITY_MANAGER"}` | `role` (자기 계정 `409`) |
| 비활성화 | `ACTIVE` | `{"account_status": "INACTIVE"}` | `account_status`, `is_active=False` (자기 계정 `409`) |
| 재활성화 | `INACTIVE` | `{"account_status": "ACTIVE"}` *(선택: `role`)* | `account_status`, `is_active=True` *(기존 `role` 유지)* |

### 1.4 사진 검사·현황·내부 AI API 상세 (API-08~15)

#### API-08 사진 검사 접수 — POST /api/inspections/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S03` (사진 검사) · `FR-O-01`, `FR-O-02` ([AI 검사 실행] 클릭) |
| Method / URL | `POST /api/inspections/` |
| 권한 (인증) | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| Request | `multipart/form-data`: `image`(JPEG·PNG, ≤10MB, 32~8000px, Pillow 내용 검증), `request_id`(≤64자) |
| 처리 방식 | 단일 요청 안에서 Job 저장 → FastAPI 호출 → 결과 저장까지 완료 후 응답 *(추후 비동기 방식으로 전환 예정)* |
| 처리 순서 | ① 파일 검증·SHA-256·중복 확인 → ② **[트랜잭션 1]** 활성 `ai_model` 고정·기본 장치 `web-upload` 확인(`is_active`)·파일 저장·Job `PROCESSING`(`source_mode='PHOTO'`, `device_id`) commit → ③ **[트랜잭션 밖]** `API-13` 호출(timeout 30초) → ④ **[트랜잭션 2]** 응답 검증·판정·`Event`+`Detection`+`Job SUCCESS` 원자적 저장 |
| 저장·참조 모델 | `inspections.AiModel`(R), `Device`(R), `InspectionJob`(C/U), `InferenceEvent`(C), `DetectionResult`(C) |
| Response | `API-09`와 동일 형식 (`status: SUCCESS`, `result` 포함) / AI 실패 시 2.2절 |
| 성공 / 실패 | 성공 `201`(신규), `200`(동일 재전송) / 실패 `400`, `401`, `403`, `409 REQUEST_CONFLICT`, `503`, `504` |
| 검증 | `V09` 형식 오류 `400`, `V10` 정상 `201`·BBox, `V11` 재전송 `200`/충돌 `409`, `V13~16`·`V19`·`V26`·`V27` |

#### API-09 검사 상태·결과 조회 — GET /api/inspections/{id}/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S03` (사진 검사) · `FR-O-02`, `FR-O-03`, `FR-O-05` (재진입, [다시 조회] 클릭) |
| Method / URL | `GET /api/inspections/{id}/` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` + **소유자** (타인 `404`) |
| Request | 경로 `id` = `job_id` |
| 처리 순서 | ① `fail_stale_jobs` 실행(2분 경과 끊긴 Job 정리) → ② 본인 Job 조회 → ③ `SUCCESS`면 Event·Detection 포함 (`PROCESSING`·`FAILED`면 `result: null`) |
| 읽을 모델 | `inspections.InspectionJob`, `InferenceEvent`, `DetectionResult` |
| Response | 아래 JSON 예시 참조 (`FAILED`도 `200`) |
| 성공 / 실패 | 성공 `200` / 실패 `401`, `403`, `404`(타인 소유 포함) |
| 검증 | `V12` 타인 Job `404`, `V20` 새로고침 복원, `V29` 3분 경과 끊긴 Job `INTERRUPTED` 전환 |

```json
{
  "job_id": "550e8400-…", "request_id": "req-001", "status": "SUCCESS",
  "created_at": "2026-12-07T01:00:00Z",
  "retry_of_job_id": null, "error_code": null, "message": null,
  "result": {
    "event_id": "…", "ai_decision": "NG", "final_decision": "NG", "reasons": ["FOREIGN_OBJECT"],
    "model_version": "v1", "rule_version": "r1",
    "image_url": "/api/inspections/550e8400-…/image/", "image_width": 640, "image_height": 480,
    "detection_count": 1,
    "detections": [{"detection_index": 0, "class_id": 3, "class_label": "insect", "confidence": 0.8, "bbox": [10, 20, 40, 60]}]
  }
}
```

| 응답 필드 | DB 저장 여부 | 값을 만드는 방법 (`03` 3.2절) |
| --- | --- | --- |
| `result.final_decision` | 계산값 (저장 안 함) | `COALESCE(human_decision, ai_decision)` |
| `result.model_version` | 조인값 (저장 안 함) | `inference_event.ai_model_id` → `ai_model.model_version` |
| `result.detections[].class_label` | 조인값 (저장 안 함) | `class_id` → 결과 모델의 `ai_model.class_map` |
| `result.image_url` | 계산값 | `API-15` 경로. 화면은 원본 사진 위에 `bbox` 좌표로 박스를 덧그림 (결과 이미지 미저장) |

#### API-10 최근 본인 Job — GET /api/inspections/current/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S03` (사진 검사) · `FR-O-02` (화면 진입 시 저장된 `job_id` 없을 때) |
| Method / URL | `GET /api/inspections/current/` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| Request | 없음 |
| 처리 순서 | ① `fail_stale_jobs` 실행 → ② 본인 당일 Job 중 `created_at` 최신 1건 조회 |
| 읽을 모델 | `inspections.InspectionJob`, `InferenceEvent`, `DetectionResult` |
| Response | `{"job": {API-09 동일 형식}}` 또는 `{"job": null}` |
| 성공 / 실패 | 성공 `200` / 실패 `401`, `403` |
| 검증 | `V20` 검사 중 새로고침 시 동일 Job 복원 |

#### API-11 당일 검사 현황 — GET /api/inspections/today/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S06` (검사 현황) · `FR-O-06` (화면 진입, [새로고침] 클릭) |
| Method / URL | `GET /api/inspections/today/` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| Request | 없음 (서버가 KST 오늘 범위 계산) |
| 처리 순서 | ① `fail_stale_jobs` 실행 → ② 본인 Job을 KST `[오늘 00:00, 내일 00:00)`로 집계 (`03` 3.1절 SQL) |
| 읽을 모델 | `inspections.InspectionJob`, `InferenceEvent` |
| Response | `{"date": "2026-12-07", "timezone": "Asia/Seoul", "total": 10, "ok": 5, "ng": 2, "unknown": 1, "failed": 1, "in_progress": 1, "as_of": "…"}` |
| 성공 / 실패 | 성공 `200` / 실패 `401`, `403` |
| 검증 | `V21` 합계식(`total = ok+ng+unknown+failed+in_progress`) 성립, `V22` KST `23:59`/`00:00` 경계 |

#### API-12 재검사 — POST /api/inspections/{id}/retry/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S03` (사진 검사) · `FR-O-05` (`FAILED` 상태에서 [재검사] 클릭) |
| Method / URL | `POST /api/inspections/{id}/retry/` |
| 권한 (인증) | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` + **소유자** (타인 `404`) |
| Request | `{"request_id": "req-002"}` (새 고유값) |
| 처리 방식 | 단일 요청 안에서 새 Job 생성 → FastAPI 호출 → 결과 저장까지 완료 후 응답 *(추후 비동기 방식으로 전환 예정)* |
| 처리 순서 | ① 원 Job `FAILED` 확인 → ② 원 `input_ref`·`image_hash`·`device_id`·`source_mode` 복사 + 활성 모델 + `retry_of_job_id` 연결해 새 Job commit → ③ `API-08`과 동일 추론·검증·저장 |
| 저장·참조 모델 | `inspections.AiModel`(R), `Device`(R), `InspectionJob`(C/R/U), `InferenceEvent`(C), `DetectionResult`(C) |
| Response | `API-09` 동일 형식 (`retry_of_job_id` 포함) / AI 실패 시 2.2절 |
| 성공 / 실패 | 성공 `201`(신규), `200`(동일 재전송) / 실패 `401`, `403`, `404`, `409 JOB_NOT_FAILED`·`REQUEST_CONFLICT`, `503`, `504` |
| 검증 | `V17` 새 Job 생성·`retry_of_job_id` 연결·동일 해시, `V18` `SUCCESS` Job 재검사 시 `409` |

#### API-13 추론 (내부 FastAPI) — POST /predict
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | 내부 호출 · `FR-O-02`, `FR-O-04` (`API-08`, `API-12`가 Job 생성 직후 호출) |
| Method / URL | `POST /predict` (`AI_SERVER_URL`) |
| 권한 (인증) | `127.0.0.1` 바인딩 + `X-Service-Key` 헤더 |
| Request | `multipart/form-data`: `image`, `job_id`, `request_id`, `model_key`, `model_version` |
| 처리 순서 | ① 서비스 키·모델 버전 확인 → ② 추론 수행 → ③ 검출 목록 반환 *(판정 미수행, Django가 ①버전 ②크기·시간 ③`class_id`·`confidence` ④`bbox` 범위 검증)* |
| 읽을·저장 모델 | 없음 (FastAPI 추론 전용, DB 미접근) |
| Response | 아래 JSON 예시 참조 *(Mock `mock_main.py` 동일 스키마)* |
| 성공 / 실패 | 성공 `200` / 실패 `400`, `401`(키 오류), `409`(모델 버전 불일치), `503` |
| 검증 | `V19` 잘못된 응답 저장 거절, `V25` Swagger 추론 일치, `V26` timeout `504`, `V27` 통합 로그 추적 |

```json
{"schema_version": "1", "job_id": "…", "request_id": "req-001", "model_key": "kimchi", "model_version": "v1",
 "image_width": 640, "image_height": 480, "input_valid": true,
 "detections": [{"class_id": 3, "confidence": 0.8, "bbox": [10, 20, 40, 60]}], "inference_ms": 30}
```

#### API-14 AI 상태 확인 (내부 FastAPI) — GET /health
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | 내부 점검 · `FR-O-02` (배포 확인·운영 점검) |
| Method / URL | `GET /health` (`AI_SERVER_URL`) |
| 권한 | `127.0.0.1` 내부 전용 |
| Request | 없음 |
| 처리 순서 | 메모리 내 AI 모델 적재 여부 확인 |
| 읽을 모델 | 없음 (FastAPI 메모리 상태) |
| Response | `{"status": "ok", "model_key": "kimchi", "model_version": "v1"}` |
| 성공 / 실패 | 성공 `200` / 실패 `503` (모델 미적재) |
| 검증 | `V24` 정상 적재 시 `200`, 모델 파일 미존재 시 `503` |

#### API-15 원본 사진 조회 — GET /api/inspections/{id}/image/
| 항목 | 내용 |
| --- | --- |
| 화면 / 기능 | `S03` (사진 검사) · `FR-O-03` (검사 결과 이미지 로드) |
| Method / URL | `GET /api/inspections/{id}/image/` |
| 권한 | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` + **소유자** (타인 `404`) |
| Request | 경로 `id` = `job_id` |
| 처리 순서 | ① 소유권 확인 → ② `input_ref` 원본 파일 바이너리 응답 *(`media/inspections/` 정적 URL 비공개, JS `apiFetch` Blob 렌더링)* |
| 읽을 모델 | `inspections.InspectionJob`, 원본 사진 파일(`media/`) |
| Response | 바이너리 (`image/jpeg` 또는 `image/png`) |
| 성공 / 실패 | 성공 `200` / 실패 `401`, `403`, `404` |
| 검증 | `V10` 정상 로드·BBox 일치, `V12` 타인 사진 `404` |

---

## 2. 요청·응답 규격 (Request and Response Standards)

### 2.1 공통 통신 및 오류 응답 규격 (Common Format and Errors)

- **형식·시각**: REST JSON (`API-08`·`13`만 `multipart/form-data`). 응답 시각은 ISO 8601 UTC(`Z`), 화면에서 KST 변환.
- **오류 통일**: `{"error_code": "INVALID_IMAGE", "message": "검사 이미지 오류", "request_id": "req-001", "job_id": null}` (존재 값만 포함). DB `error_message`는 Serializer `source="error_message"`로 매핑하고 DRF 기본 오류도 커스텀 예외 처리기에서 통일.

| HTTP | 의미 (Meaning) | 대표 `error_code` |
| :---: | --- | --- |
| `400` / `401` | 입력 오류 / 미인증·토큰 만료 | `VALIDATION_ERROR`, `INVALID_IMAGE`, `FILE_TOO_LARGE` / `INVALID_CREDENTIALS`, `TOKEN_INVALID` |
| `403` / `404` | 상태·역할 불일치 / 없음·타인 소유 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` / `NOT_FOUND` |
| `409` | 중복·상태 충돌 | `USERNAME_TAKEN`, `REQUEST_CONFLICT`, `JOB_NOT_FAILED`, `SELF_CHANGE_FORBIDDEN` |
| `503` / `504` | 서비스 불가 / AI 시간 초과 | `NO_ACTIVE_MODEL`, `AI_UNAVAILABLE`, `AI_RESPONSE_INVALID` / `AI_TIMEOUT` |

### 2.2 AI 검사 실패 응답 분기 (AI Failure Responses)

| 실패 상황 (`API-08`, `12`) | `Job.error_code` | HTTP | 응답 `job_id` | 비고 |
| --- | --- | --- | :---: | --- |
| 활성 모델 없음 (Job 생성 전) | — (Job 없음) | `503 NO_ACTIVE_MODEL` | `null` | 재검사 버튼 숨김 |
| FastAPI 연결 실패 / `503` | `AI_UNAVAILABLE` | `503` | 있음 | Job `FAILED`, 재검사 가능 |
| FastAPI 시간 초과 (30초) | `AI_TIMEOUT` | `504` | 있음 | Job `FAILED`, 재검사 가능 |
| 응답 검증 실패 / `200`·`503` 외 응답 | `AI_RESPONSE_INVALID` | `503` | 있음 | Job `FAILED`, 재검사 가능 |
| 결과 DB 저장 실패 | `SAVE_FAILED` | `500` (비JSON) | 없음 | 화면 동일 `request_id` 1회 재전송 → `200 FAILED` |

---

## 3. 인증 및 접근 권한 (Authentication and Authorization)

| 항목 (Item) | 기준 (Rule) |
| --- | --- |
| JWT·CSRF | `Authorization: Bearer <access>`(15분, JS 메모리), `refresh`(7일, `HttpOnly·Secure·SameSite=Lax` 쿠키). `API-04`·`05`는 `csrf_protect` + `X-CSRFToken` 필수(`ensure_csrf_cookie`로 발급) |
| 장치(카메라) 인증 | 카메라는 사람처럼 JWT 로그인을 하지 않고 `device_code` + 장치 인증키로 인증할 예정(`03` 2.7절, DB에는 키 해시만 저장). 카메라 전송 접수 API는 카메라 Job의 `user_id` 처리 방식이 정해진 뒤 추가하며, 현재 접수는 웹 업로드(`API-08`, 기본 장치 `web-upload`)만 사용 |
| 내부 AI 인증 | `API-13`·`14`는 `127.0.0.1` 바인딩 + `X-Service-Key` 헤더 검증 (`AI_SERVER_URL`, `AI_SERVICE_KEY` 환경 변수 주입) |
| 서버 권한 순서 | ① 로그인(`IsAuthenticated`) → ② 계정 활성(`IsActiveAccount`) → ③ 역할(`IsOperator` / `IsAdminRole`) → ④ 소유권(`filter(user=request.user)`, 타인 `404`) |
| 구현 주의사항 | `SIMPLE_JWT["CHECK_USER_IS_ACTIVE"]=False`로 두고 `IsActiveAccount`가 `403 ACCOUNT_INACTIVE` 차단. `authenticate()`·`TokenObtainPairView`·`IsAdminUser` 미사용. 모든 View에 권한 클래스 명시 |