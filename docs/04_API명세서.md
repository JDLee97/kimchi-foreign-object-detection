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
| `API-05` | `POST /api/auth/logout/` | 헤더 / `FR-C-02` | `AllowAny` + `refresh` 쿠키 + CSRF | `token_blacklist`(C) |
| `API-06` | `GET /api/users/` | `S04` / `FR-A-01` | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` | `app_user`(R) |
| `API-07` | `PATCH /api/users/{id}/` | `S04` / `FR-A-01,02` | `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` | `app_user`(R, U) |
| `API-08` | `POST /api/inspections/` | `S03` / `FR-O-01,02` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `ai_model`(R), `job`(C/R/U), `event`(C), `detection`(C) |
| `API-09` | `GET /api/inspections/{id}/` | `S03` / `FR-O-02,03,05` | `IsOperator` + **소유자** (타인 `404`) | `job`(R/U*), `event`(R), `detection`(R) |
| `API-10` | `GET /api/inspections/current/` | `S03` / `FR-O-02` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `job`(R/U*), `event`(R), `detection`(R) |
| `API-11` | `GET /api/inspections/today/` | `S06` / `FR-O-06` | `IsAuthenticated`, `IsActiveAccount`, `IsOperator` | `job`(R/U*), `event`(R) |
| `API-12` | `POST /api/inspections/{id}/retry/` | `S03` / `FR-O-05` | `IsOperator` + **소유자** (타인 `404`) | `ai_model`(R), `job`(C/R/U), `event`(C), `detection`(C) |
| `API-13` | `POST /predict` | 내부 / `FR-O-02,04` | `127.0.0.1` + `X-Service-Key` | FastAPI 추론 전용 (DB 미접근) |
| `API-14` | `GET /health` | 내부 / `FR-O-02` | `127.0.0.1` | FastAPI 상태 확인 |
| `API-15` | `GET /api/inspections/{id}/image/` | `S03` / `FR-O-03` | `IsOperator` + **소유자** (타인 `404`) | `job`(R), `media/` 바이너리 |

### 1.2 인증 API 상세 (API-01~05)

#### API-01 회원가입 — POST /api/auth/register/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S02` (회원가입) · 기능 `FR-C-01` ([가입하기] 클릭) · 권한 `AllowAny` |
| 요청 (Request) | `{"username", "password", "password_confirm", "name", "phone", "email"}` |
| 처리 (Processing) | 형식·비번 일치 검증 → 아이디 중복 재검사 → 해시 저장 → `PENDING`·`role=NULL`·`is_active=false` 생성 *(요청 `role` 무시)* |
| 응답 / 오류 | `201` `{"id": 12, "username": "worker01", "account_status": "PENDING"}` / `400`, `409 USERNAME_TAKEN` |

#### API-02 아이디 중복 확인 — GET /api/auth/username-check/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S02` (회원가입) · 기능 `FR-C-01` ([중복 확인] 클릭) · 권한 `AllowAny` |
| 요청 / 처리 | 쿼리 `username` → 형식 검증(4~30자) → `app_user` 존재 조회 *(최종 차단은 `API-01` + DB `UNIQUE`)* |
| 응답 / 오류 | `200` `{"username": "worker01", "available": true}` / `400` |

#### API-03 로그인 — POST /api/auth/login/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S01` (로그인) · 기능 `FR-C-02` ([로그인] 클릭) · 권한 `AllowAny` |
| 요청 (Request) | `{"username", "password"}` |
| 처리 (Processing) | 사용자 조회 → `check_password` 확인 → `account_status`·`role` 확인 → Simple JWT 발급 + `refresh` HttpOnly 쿠키 설정 *(`403`은 비번 일치 시에만 반환)* |
| 응답 / 오류 | `200` `{"access": "…", "expires_in": 900, "user": {"id": 12, "username": "worker01", "name": "김작업", "role": "OPERATOR"}}` + `Set-Cookie: refresh=…` / `400`, `401 INVALID_CREDENTIALS`, `403 ACCOUNT_PENDING`·`ACCOUNT_INACTIVE` |

#### API-04 토큰 갱신 — POST /api/auth/refresh/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 전체 (로그인 후) · 기능 `FR-C-02`, `03` (`bootAuth`, `401` 시 1회) · 권한 `refresh` 쿠키 + CSRF |
| 요청 / 처리 | 본문 없음(`X-CSRFToken` 헤더) → 쿠키 검증·블랙리스트 확인·계정 `ACTIVE` 재확인 → 새 `access` + `refresh` 회전 |
| 응답 / 오류 | `200` (`API-03` 동일 형식) + 새 `Set-Cookie` / `401 TOKEN_INVALID`, `403 ACCOUNT_INACTIVE` |

#### API-05 로그아웃 — POST /api/auth/logout/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 공통 헤더 · 기능 `FR-C-02` ([로그아웃] 클릭) · 권한 `refresh` 쿠키 + CSRF |
| 요청 / 처리 / 응답 | 본문 없음(`X-CSRFToken`) → `refresh` 블랙리스트 등록·쿠키 삭제 → `204` *(이미 폐기된 토큰도 `204`)* |

### 1.3 회원·권한 관리 API 상세 (API-06~07)

#### API-06 회원 목록 — GET /api/users/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S04` (회원 및 권한 관리) · 기능 `FR-A-01` (진입, [조회]) · 권한 `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` |
| 요청 / 처리 | 쿼리 `status` ∈ `PENDING`/`ACTIVE`/`INACTIVE`/`ALL` (기본 `PENDING`) → `created_at` 내림차순 조회 (`password` 미포함) |
| 응답 / 오류 | `200` `{"count": 1, "results": [{"id": 12, "username": "worker01", "name": "김작업", "phone": null, "email": "a@b.c", "created_at": "…", "account_status": "PENDING", "role": null}]}` / `400`, `401`, `403` |

#### API-07 승인·역할·비활성화 — PATCH /api/users/{id}/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S04` (회원 및 권한 관리) · 기능 `FR-A-01`, `02` (확인 영역 [저장]) · 권한 `IsAuthenticated`, `IsActiveAccount`, `IsAdminRole` |
| 응답 / 오류 | `200` (`API-06` 단일 항목 동일) / `400`(역할 없는 승인·불가 전이), `401`, `403`, `404`, `409 SELF_CHANGE_FORBIDDEN` |

| 동작 (Action) | 허용 상태 | Request JSON | DB 갱신 (`app_user`) |
| --- | :---: | --- | --- |
| 가입 승인 | `PENDING` | `{"account_status": "ACTIVE", "role": "OPERATOR"}` | `account_status`, `is_active=True`, `role`, `approved_by/at` |
| 역할 변경 | `ACTIVE` | `{"role": "QUALITY_MANAGER"}` | `role` (자기 계정 `409`) |
| 비활성화 | `ACTIVE` | `{"account_status": "INACTIVE"}` | `account_status`, `is_active=False`, `deactivated_at=now` (자기 계정 `409`) |
| 재활성화 | `INACTIVE` | `{"account_status": "ACTIVE"}` *(선택: `role`)* | `account_status`, `is_active=True`, `deactivated_at=NULL` *(기존 `role` 유지)* |

### 1.4 사진 검사·현황·내부 AI API 상세 (API-08~15)

#### API-08 사진 검사 접수 — POST /api/inspections/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S03` (사진 검사) · 기능 `FR-O-01`, `02` ([AI 검사 실행]) · 권한 `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| 요청 (Request) | `multipart/form-data`: `image`(JPEG·PNG, ≤10MB, 32~8000px, Pillow 내용 검증), `request_id`(≤64자) |
| 처리 (Processing) | ① 파일 검증·SHA-256·중복 확인 → ② **[트랜잭션 1]** 활성 `ai_model` 고정·파일 저장·Job `PROCESSING` commit → ③ **[트랜잭션 밖]** `API-13` 호출(timeout 30초) → ④ **[트랜잭션 2]** 응답 검증·판정·`Event`+`Detection`+`Job SUCCESS` 원자적 저장 |
| 응답 / 오류 | `201` (`API-09` 동일) / 동일 재전송 `200` / AI 실패 2.2절 / `400`, `401`, `403`, `409 REQUEST_CONFLICT`, `503`, `504` |

#### API-09 검사 상태·결과 조회 — GET /api/inspections/{id}/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S03` (사진 검사) · 기능 `FR-O-02`, `03`, `05` (재진입, [다시 조회]) · 권한 `IsOperator` + 소유자 (타인 `404`) |
| 요청 / 처리 | 경로 `id` = `job_id` → `fail_stale_jobs` 실행 → 본인 Job 조회 (`SUCCESS`면 Event·Detection 포함, `PROCESSING`·`FAILED`면 `result: null`) |
| 응답 / 오류 | `200` (`FAILED`도 `200`, 아래 JSON 예시) / `401`, `403`, `404` |

```json
{
  "job_id": "550e8400-…", "request_id": "req-001", "status": "SUCCESS",
  "created_at": "2026-12-07T01:00:00Z", "finished_at": "2026-12-07T01:00:03Z",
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

#### API-10 최근 본인 Job — GET /api/inspections/current/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S03` (사진 검사) · 기능 `FR-O-02` (진입 시 `job_id` 미기억) · 권한 `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| 처리 / 응답 / 오류 | `fail_stale_jobs` → 본인 당일 최신 1건 → `200` `{"job": {API-09 동일}}` 또는 `{"job": null}` / `401`, `403` |

#### API-11 당일 검사 현황 — GET /api/inspections/today/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S06` (검사 현황) · 기능 `FR-O-06` (진입, [새로고침]) · 권한 `IsAuthenticated`, `IsActiveAccount`, `IsOperator` |
| 처리 / 응답 / 오류 | `fail_stale_jobs` → 본인 KST 오늘 집계(`03` 3.1절) → `200` `{"date": "2026-12-07", "timezone": "Asia/Seoul", "total": 10, "ok": 5, "ng": 2, "unknown": 1, "failed": 1, "in_progress": 1, "as_of": "…"}` / `401`, `403` |

#### API-12 재검사 — POST /api/inspections/{id}/retry/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S03` (사진 검사) · 기능 `FR-O-05` (`FAILED` 시 [재검사]) · 권한 `IsOperator` + 소유자 (타인 `404`) |
| 요청 / 처리 | `{"request_id": "req-002"}` → 원 Job `FAILED` 확인 → 원 `input_ref`·`image_hash` 복사 + `retry_of_job_id` 연결해 새 Job 생성 → `API-08`과 동일 추론·저장 |
| 응답 / 오류 | `201` (`API-09` 동일, `retry_of_job_id` 포함) / 재전송 `200` / AI 실패 2.2절 / `401`, `403`, `404`, `409 JOB_NOT_FAILED`·`REQUEST_CONFLICT`, `503`, `504` |

#### API-13 추론 (내부 FastAPI) — POST /predict
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 없음 (내부) · 기능 `FR-O-02`, `04` (`API-08`, `12` 호출) · 권한 `127.0.0.1` + `X-Service-Key` |
| 요청 (Request) | `multipart/form-data`: `image`, `job_id`, `request_id`, `model_key`, `model_version` |
| 처리 / 검증 | 모델 버전 확인 → 추론 → 검출 목록 반환(판정 미수행). **Django 응답 검증**: ① `model_key/version` 일치 ② `width/height > 0`, `inference_ms >= 0` ③ `class_id ∈ class_map`, `0 ≤ confidence ≤ 1` ④ `bbox` 이미지 범위 내 |
| 응답 / 오류 | `200` (아래 JSON, Mock 동일 스키마) / `400`, `401`, `409`(버전 불일치), `503` |

```json
{"schema_version": "1", "job_id": "…", "request_id": "req-001", "model_key": "kimchi", "model_version": "v1",
 "image_width": 640, "image_height": 480, "input_valid": true,
 "detections": [{"class_id": 3, "confidence": 0.8, "bbox": [10, 20, 40, 60]}], "inference_ms": 30}
```

#### API-14 AI 상태 확인 (내부 FastAPI) — GET /health
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 없음 (내부) · 기능 `FR-O-02` (배포·운영 점검) · 권한 `127.0.0.1` |
| 응답 / 오류 | `200` `{"status": "ok", "model_key": "kimchi", "model_version": "v1"}` / 모델 미적재 `503` |

#### API-15 원본 사진 조회 — GET /api/inspections/{id}/image/
| 항목 (Item) | 내용 (Detail) |
| --- | --- |
| 연결 (Link) | 화면 `S03` (사진 검사) · 기능 `FR-O-03` (결과 이미지 로드) · 권한 `IsOperator` + 소유자 (타인 `404`) |
| 처리 / 응답 / 오류 | 소유권 확인 → `input_ref` 바이너리 응답(`media/inspections/` 정적 URL 비공개, JS `apiFetch` Blob 렌더링) → `200` `image/jpeg`·`png` / `401`, `403`, `404` |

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
| 내부 AI 인증 | `API-13`·`14`는 `127.0.0.1` 바인딩 + `X-Service-Key` 헤더 검증 (`AI_SERVER_URL`, `AI_SERVICE_KEY` 환경 변수 주입) |
| 서버 권한 순서 | ① 로그인(`IsAuthenticated`) → ② 계정 활성(`IsActiveAccount`) → ③ 역할(`IsOperator` / `IsAdminRole`) → ④ 소유권(`filter(user=request.user)`, 타인 `404`) |
| 구현 주의사항 | `SIMPLE_JWT["CHECK_USER_IS_ACTIVE"]=False`로 두고 `IsActiveAccount`가 `403 ACCOUNT_INACTIVE` 차단. `authenticate()`·`TokenObtainPairView`·`IsAdminUser` 미사용. 모든 View에 권한 클래스 명시 |
