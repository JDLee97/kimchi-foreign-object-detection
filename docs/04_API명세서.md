# 04. API명세서

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | 조각김치 AI 이물검사 시스템 |
| 문서 버전 | v1.1 |
| 작성일 | 2026-12-23 |
| 문서 목적 | API 목록, 요청·응답 규격, 인증 및 접근 권한 정의 |
| 설계 원본 | [02. 설계산출물 (Google Sheets)](https://docs.google.com/spreadsheets/d/1lmReX_Pj8o9dGtlHt9lbvfaSdjkcYarCk_cqQI-3d2c/edit) |
| 관련 문서 | [01. 기능정의서](01_기능정의서.md) · [02. ERD](02_ERD.md) · [03. 테이블명세서](03_테이블명세서.md) · [05. 화면설계서](05_화면설계서.md) · [06. 실행검증및연결도](06_실행검증및연결도.md) |

## 목차

- [1. 개요](#1-개요)
  - [1.1 호출 순서: 실시간 검사](#11-호출-순서-실시간-검사)
  - [1.2 호출 순서: 사진 검사](#12-호출-순서-사진-검사)
- [2. API 목록](#2-api-목록)
- [3. 공통 Request·Response](#3-공통-requestresponse)
  - [3.1 요청·응답 형식](#31-요청응답-형식)
  - [3.2 오류 응답](#32-오류-응답)
  - [3.3 작업 실패 코드](#33-작업-실패-코드)
  - [3.4 인증 및 접근 권한](#34-인증-및-접근-권한)
- [4. API 상세 명세](#4-api-상세-명세)
  - [4.1 인증](#41-인증)
  - [4.2 회원 관리](#42-회원-관리)
  - [4.3 사진 검사 및 당일 현황](#43-사진-검사-및-당일-현황)
  - [4.4 실시간 검사](#44-실시간-검사)
  - [4.5 품질 현황](#45-품질-현황)
  - [4.6 데이터 집계](#46-데이터-집계)
  - [4.7 AI 모델 관리](#47-ai-모델-관리)
- [5. 변경 이력](#5-변경-이력)

---

## 1. 개요

| 항목 | 내용 |
| --- | --- |
| 서비스 API | Django REST Framework, `http://127.0.0.1:8000` |
| AI 서버 API | FastAPI, 로컬 `http://127.0.0.1:8001`, Docker 내부 `http://ai-server:8001` |
| 인증 | JWT Bearer (access 15분, refresh 7일) |
| API 수 | 29개 (서비스 27, AI 서버 2) |

브라우저는 서비스 API만 호출한다. AI 서버 API는 Django와 Celery 워커만 호출한다.

### 1.1 호출 순서: 실시간 검사

| 순서 | 호출 | 처리 |
| --- | --- | --- |
| 1 | 브라우저 → Django (API-17) | `live_session`을 `RUNNING`으로 생성하고 `201`과 `session_id` 반환 |
| 2 | 브라우저 → Django (API-19), 5초마다 | 프레임을 Redis에 작업으로 등록하고 `202`와 `event_id` 반환 |
| 3 | Celery 워커 → AI 서버 (API-13) | 프레임을 추론하고 검출 목록 반환 |
| 4 | Celery 워커 → PostgreSQL | 판정 후 결과 저장. NG이면 증빙 이미지 저장 |
| 5 | 브라우저 → Django (API-18), 1초마다 | 최근 판정과 박스 조회 |
| 6 | 브라우저 → Django (API-20) | 세션을 `ENDED`로 변경하고 종료 시각 기록 |

2~5는 세션을 종료할 때까지 반복한다.

### 1.2 호출 순서: 사진 검사

| 순서 | 호출 | 처리 |
| --- | --- | --- |
| 1 | 브라우저 → Django (API-08) | `inspection_job`을 `PROCESSING`으로 생성하고 Redis에 작업 등록 후 `202`와 `job_id` 반환 |
| 2 | Celery 워커 → AI 서버 (API-13) | 사진을 추론하고 검출 목록 반환 |
| 3 | Celery 워커 → PostgreSQL | 판정 후 결과를 저장하고 작업을 `SUCCESS`로 변경 |
| 4 | 브라우저 → Django (API-09), 1초마다 최대 90회 | 작업 상태와 결과 조회 |
| 5 | 브라우저 → Django (API-15) | 원본 사진을 불러와 박스 표시 |

---

## 2. API 목록

| API ID | 기능명 | Method | Endpoint | 기능 ID | 화면 | 권한 | 구현 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [API-01](#api-01-회원가입) | 회원가입 | `POST` | `/api/auth/register/` | FR-C-01 | S02 | 누구나 | 완료 |
| [API-02](#api-02-아이디-중복-확인) | 아이디 중복 확인 | `GET` | `/api/auth/username-check/` | FR-C-01 | S02 | 누구나 | 완료 |
| [API-03](#api-03-로그인) | 로그인 | `POST` | `/api/auth/login/` | FR-C-02 | S01 | 누구나 | 완료 |
| [API-04](#api-04-토큰-갱신) | 토큰 갱신 | `POST` | `/api/auth/refresh/` | FR-C-02, FR-C-03 | 공통 | 누구나 | 완료 |
| [API-05](#api-05-로그아웃) | 로그아웃 | `POST` | `/api/auth/logout/` | FR-C-02 | 공통 | 누구나 | 완료 |
| [API-06](#api-06-회원-목록-조회) | 회원 목록 조회 | `GET` | `/api/users/` | FR-A-01 | S09 | 관리자 | 완료 |
| [API-07](#api-07-회원-승인역할-변경비활성화) | 회원 승인·역할 변경·비활성화 | `PATCH` | `/api/users/{id}/` | FR-A-02 | S09 | 관리자 | 완료 |
| [API-08](#api-08-사진-검사-접수) | 사진 검사 접수 | `POST` | `/api/inspections/` | FR-O-01, FR-O-02 | S03 | 작업자 | 완료 |
| [API-09](#api-09-검사-상태결과-조회) | 검사 상태·결과 조회 | `GET` | `/api/inspections/{id}/` | FR-O-02, FR-O-03, FR-O-05 | S03 | 작업자 본인 | 완료 |
| [API-10](#api-10-최근-본인-검사-조회) | 최근 본인 검사 조회 | `GET` | `/api/inspections/current/` | FR-O-05 | S03 | 작업자 | 완료 |
| [API-11](#api-11-당일-검사-현황) | 당일 검사 현황 | `GET` | `/api/inspections/today/` | FR-O-06 | S05 | 작업자 | 완료 |
| [API-12](#api-12-재검사) | 재검사 | `POST` | `/api/inspections/{id}/retry/` | FR-O-05 | S03 | 작업자 본인 | 완료 |
| [API-13](#api-13-ai-추론) | AI 추론 | `POST` | `/predict` | FR-O-02, FR-O-04 | 내부 | 내부 전용 | 수정 필요 |
| [API-14](#api-14-ai-상태-확인) | AI 상태 확인 | `GET` | `/health` | FR-O-04 | 내부 | 내부 전용 | 수정 필요 |
| [API-15](#api-15-원본-사진-조회) | 원본 사진 조회 | `GET` | `/api/inspections/{id}/image/` | FR-O-03 | S03 | 작업자 본인 | 완료 |
| [API-16](#api-16-카메라-목록-조회) | 카메라 목록 조회 | `GET` | `/api/devices/` | FR-D-01, FR-O-07 | S04, S07 | 작업자, 관리자 | 완료 |
| [API-17](#api-17-실시간-세션-시작) | 실시간 세션 시작 | `POST` | `/api/live-sessions/` | FR-O-07 | S04 | 작업자 | 완료 |
| [API-18](#api-18-최근-세션결과-조회) | 최근 세션·결과 조회 | `GET` | `/api/live-sessions/current/` | FR-O-07, FR-O-08, FR-O-09 | S04 | 작업자 | 완료 |
| [API-19](#api-19-실시간-프레임-접수) | 실시간 프레임 접수 | `POST` | `/api/live-sessions/{id}/frames/` | FR-O-08, FR-O-09 | S04 | 세션을 시작한 작업자 | 완료 |
| [API-20](#api-20-실시간-세션-종료) | 실시간 세션 종료 | `POST` | `/api/live-sessions/{id}/end/` | FR-O-07 | S04 | 세션을 시작한 작업자 | 완료 |
| [API-21](#api-21-카메라-상태-변경재연결) | 카메라 상태 변경·재연결 | `PATCH` | `/api/live-sessions/{id}/camera-status/` | FR-O-07 | S04 | 세션을 시작한 작업자 | 완료 |
| [API-22](#api-22-현황-조회) | 현황 조회 | `GET` | `/api/dashboard/daily/` | FR-A-03 | S06 | 관리자 | 완료 |
| [API-23](#api-23-집계-실행) | 집계 실행 | `POST` | `/api/pipeline-runs/` | FR-D-02 | S07 | 관리자 | 완료 |
| [API-24](#api-24-실행-이력게시-상태-조회) | 실행 이력·게시 상태 조회 | `GET` | `/api/pipeline-runs/` | FR-D-03, FR-D-04 | S07 | 관리자 | 완료 |
| [API-25](#api-25-실행-상세-조회) | 실행 상세 조회 | `GET` | `/api/pipeline-runs/{run_id}/` | FR-D-03 | S07 | 관리자 | 완료 |
| [API-26](#api-26-집계-재처리) | 집계 재처리 | `POST` | `/api/pipeline-runs/{run_id}/retry/` | FR-D-04 | S07 | 관리자 | 완료 |
| [API-27](#api-27-ai-모델-목록-조회) | AI 모델 목록 조회 | `GET` | `/api/models/` | FR-A-04 | S08 | 관리자 | 완료 |
| [API-28](#api-28-버전별-판정-분포-조회) | 버전별 판정 분포 조회 | `GET` | `/api/models/distribution/` | FR-A-04 | S08 | 관리자 | 완료 |
| [API-29](#api-29-모델-활성화되돌리기) | 모델 활성화·되돌리기 | `POST` | `/api/models/{id}/activate/` | FR-A-05 | S08 | 관리자 | 예정 |

구현은 2026-12-23 `main` 브랜치 기준이며, API-11, 16~28은 `hasol` 브랜치 기준이다. `수정 필요`는 동작하지만 이 문서와 다른 부분이 있는 API이며 각 상세에 변경 내용을 표시한다. `예정` API의 클래스명은 구현 시 달라질 수 있다.

---

## 3. 공통 Request·Response

### 3.1 요청·응답 형식

| 항목 | 기준 |
| --- | --- |
| 본문 형식 | `application/json; charset=utf-8`. 이미지 업로드(API-08, 13, 19)는 `multipart/form-data` |
| 인증 헤더 | `Authorization: Bearer {access}` |
| 시각 | ISO 8601 UTC (`2026-12-22T01:10:00Z`). 화면에서 KST로 변환 |
| 날짜 | `YYYY-MM-DD` (KST 기준) |
| 값 없음 | 0이나 빈 문자열이 아닌 `null` |

### 3.2 오류 응답

```json
{
  "error_code": "REQUEST_CONFLICT",
  "message": "이미 다른 사진에 사용한 요청입니다",
  "request_id": "req-001",
  "job_id": null
}
```

| 필드 | 포함 조건 | 설명 |
| --- | --- | --- |
| `error_code` | 항상 | 오류 식별 코드. 화면 분기에 사용 |
| `message` | 항상 | 사용자 안내 문구 |
| `request_id`, `job_id` | 검사 API | 요청 식별자, 생성된 작업 번호 |
| `fields` | 입력 검증 오류 | 필드별 오류 목록 |

AI 서버(API-13, 14)의 오류는 FastAPI 기본 형식 `{"detail": "…"}`을 사용한다.

| HTTP | `error_code` | 의미 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 입력값 오류 |
| 400 | `INVALID_IMAGE` | 이미지 형식 또는 해상도 오류 |
| 400 | `FILE_TOO_LARGE` | 이미지 10MB 초과 |
| 401 | `INVALID_CREDENTIALS` | 아이디 또는 비밀번호 오류 |
| 401 | `TOKEN_INVALID` | 토큰 없음, 만료, 위조, 폐기 |
| 403 | `ACCOUNT_PENDING` | 승인 대기 계정 |
| 403 | `ACCOUNT_INACTIVE` | 비활성 계정 |
| 403 | `PERMISSION_DENIED` | 역할 권한 없음 |
| 404 | `NOT_FOUND` | 대상 없음 또는 다른 사용자의 데이터 |
| 409 | `USERNAME_TAKEN` | 아이디 중복 |
| 409 | `SELF_CHANGE_FORBIDDEN` | 본인 계정 변경 불가 |
| 409 | `REQUEST_CONFLICT` | 이미 사용한 `request_id` |
| 409 | `JOB_NOT_FAILED` | 실패하지 않은 검사 재검사 |
| 409 | `SESSION_RUNNING` | 진행 중인 세션 있음 |
| 409 | `SESSION_NOT_RUNNING` | 진행 중이 아닌 세션 |
| 409 | `SESSION_ALREADY_ENDED` | 이미 종료된 세션 |
| 409 | `RUN_IN_PROGRESS` | 실행 중인 집계 있음 |
| 409 | `RUN_NOT_FAILED` | 실패하지 않은 집계 재처리 |
| 503 | `NO_ACTIVE_MODEL` | 적용 중인 모델 없음 |
| 503 | `QUEUE_UNAVAILABLE` | 작업 큐(Redis) 연결 실패 |
| 503 | `MODEL_NOT_LOADED` | AI 서버에 모델 적재 불가 |
| 503 | `AI_UNAVAILABLE`, `AI_RESPONSE_INVALID` | AI 연결 실패, 응답 오류 (동기 모드) |
| 504 | `AI_TIMEOUT` | AI 응답 30초 초과 (동기 모드) |

### 3.3 작업 실패 코드

비동기로 처리한 사진 검사의 실패는 HTTP 오류가 아니라 `inspection_job.error_code`로 확인한다. 조회 API는 `200`으로 응답한다.

| `error_code` | 원인 | 재검사 |
| --- | --- | :---: |
| `AI_UNAVAILABLE` | AI 서버 연결 실패 또는 모델 미적재 | 가능 |
| `AI_TIMEOUT` | AI 응답 30초 초과 | 가능 |
| `AI_RESPONSE_INVALID` | 응답 형식, 모델 버전, 클래스, 박스 범위 오류 | 가능 |
| `SAVE_FAILED` | 결과 저장 실패 | 가능 |
| `INTERRUPTED` | 2분 넘게 처리 중 | 가능 |
| `QUEUE_UNAVAILABLE` | 작업 큐 등록 실패 | 가능 |

### 3.4 인증 및 접근 권한

| 항목 | 기준 |
| --- | --- |
| access 토큰 | 15분. 응답 본문으로 전달하고 화면은 메모리에만 보관 |
| refresh 토큰 | 7일. `HttpOnly`, `Secure`, `SameSite=Lax` 쿠키. 갱신할 때마다 교체하고 이전 토큰은 폐기 |
| CSRF | 쿠키를 사용하는 API-04, 05는 `X-CSRFToken` 헤더 필수 |
| 내부 인증 | API-13은 `X-Service-Key` 헤더로 확인 |

권한은 다음 순서로 확인한다 (FR-C-04).

| 순서 | 확인 | 권한 클래스 | 실패 시 |
| --- | --- | --- | --- |
| 1 | 로그인 여부 | `IsAuthenticated` | 401 |
| 2 | 계정 활성 상태 | `IsActiveAccount` | 403 |
| 3 | 역할 | `IsOperator` 또는 `IsAdminRole` | 403 |
| 4 | 소유자 | 본인 데이터로 조회 범위 제한 | 404 |

---

## 4. API 상세 명세

### 4.1 인증

#### API-01 회원가입

```http
POST /api/auth/register/
```

가입을 신청한다. 승인 대기(`PENDING`) 상태이며 역할은 없다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-C-01 | S02 | 없음 | 누구나 | app_user (C, R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `username` | string | Y | 영문 소문자·숫자·`_`, 4~30자 |
| `password` | string | Y | 8자 이상. 숫자만, 흔한 비밀번호, 아이디와 비슷한 값 불가 |
| `password_confirm` | string | Y | `password`와 동일 |
| `name` | string | Y | 50자 이하 |
| `email` | string | Y | 이메일 형식, 254자 이하 |

```json
{
  "username": "worker02",
  "password": "********",
  "password_confirm": "********",
  "name": "홍길동",
  "email": "worker02@example.com"
}
```

**응답** `201` 가입 신청 완료

```json
{
  "id": 3,
  "username": "worker02",
  "account_status": "PENDING"
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 필수값 누락, 형식 오류, 비밀번호 불일치 |
| 409 | `USERNAME_TAKEN` | 이미 사용 중인 아이디 |

**처리 규칙**

- 요청에 `role`이나 `account_status`를 넣어도 무시한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · RegisterView.post` | 완료 | V01, V02, A01-400 |

#### API-02 아이디 중복 확인

```http
GET /api/auth/username-check/
```

아이디 형식과 사용 가능 여부를 확인한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-C-01 | S02 | 없음 | 누구나 | app_user (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `username` | query | Y | 확인할 아이디 |

**응답** `200` 조회 성공

```json
{
  "username": "sangjik",
  "available": false
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 아이디 형식 오류 |

**처리 규칙**

- 최종 중복 차단은 API-01과 DB UNIQUE 제약에서 수행한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · UsernameCheckView.get` | 완료 | A02-200, A02-400 |

#### API-03 로그인

```http
POST /api/auth/login/
```

비밀번호와 계정 상태를 확인하고 토큰을 발급한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-C-02 | S01 | 없음 | 누구나 | app_user (R), token_blacklist_outstandingtoken (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `username` | string | Y | 아이디 |
| `password` | string | Y | 비밀번호 |

```json
{
  "username": "worker01",
  "password": "********"
}
```

**응답** `200` 로그인 성공. `Set-Cookie: refresh=…` (HttpOnly) 포함

```json
{
  "access": "eyJ…",
  "expires_in": 900,
  "user": {
    "id": 3,
    "username": "sangjik",
    "name": "상직",
    "role": "OPERATOR"
  }
}
```

| 필드 | 설명 |
| --- | --- |
| `access` | access 토큰. 화면은 메모리에만 보관 |
| `expires_in` | access 토큰 유효 시간(초) |
| `user.role` | `OPERATOR`이면 S03, `ADMIN`이면 S06으로 이동 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 아이디 또는 비밀번호 누락 |
| 401 | `INVALID_CREDENTIALS` | 아이디 또는 비밀번호 오류 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE` | 승인 대기 또는 비활성 계정 |

**처리 규칙**

- 계정 상태 안내는 비밀번호가 맞을 때만 반환한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · LoginView.post` | 완료 | V03, V05, V31, A03-400, A03-401, A03-403 |

#### API-04 토큰 갱신

```http
POST /api/auth/refresh/
```

refresh 쿠키로 access 토큰을 새로 발급하고 refresh 토큰을 교체한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-C-02, FR-C-03 | 공통 | refresh 쿠키 + CSRF | 누구나 | app_user (R), token_blacklist_outstandingtoken (C), token_blacklist_blacklistedtoken (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `refresh` | cookie | Y | 브라우저가 자동 전송 |
| `X-CSRFToken` | header | Y | CSRF 토큰 |

**응답** `200` API-03과 같은 형식. 새 refresh 쿠키 포함

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | refresh 토큰 없음, 만료, 폐기 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE` | 승인 대기 또는 비활성 계정 |
| 403 | - | CSRF 검증 실패 |

**처리 규칙**

- 사용한 refresh 토큰은 블랙리스트에 등록되어 재사용할 수 없다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · RefreshView.post` | 완료 | V06, A04-200, A04-403 |

#### API-05 로그아웃

```http
POST /api/auth/logout/
```

refresh 토큰을 폐기하고 쿠키를 삭제한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-C-02 | 공통 | refresh 쿠키 + CSRF | 누구나 | token_blacklist_outstandingtoken (R), token_blacklist_blacklistedtoken (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `refresh` | cookie | N | 브라우저가 자동 전송 |
| `X-CSRFToken` | header | Y | CSRF 토큰 |

**응답** `204` 로그아웃 완료. 본문 없음

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 403 | - | CSRF 검증 실패 |

**처리 규칙**

- 이미 폐기된 토큰이어도 `204`를 반환한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · LogoutView.post` | 완료 | V06 |

### 4.2 회원 관리

#### API-06 회원 목록 조회

```http
GET /api/users/
```

회원을 계정 상태별로 가입일 최신순으로 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-01 | S09 | JWT | 관리자 | app_user (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `status` | query | N | `PENDING`(기본), `ACTIVE`, `INACTIVE`, `ALL` |

**응답** `200` 조회 성공

```json
{
  "count": 1,
  "results": [
    {
      "id": 2,
      "username": "worker01",
      "name": "작업자",
      "email": "worker01@example.com",
      "created_at": "2026-12-15T03:09:39Z",
      "account_status": "ACTIVE",
      "role": "OPERATOR"
    }
  ]
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 잘못된 `status` 값 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 비밀번호는 응답에 포함하지 않는다.
- 페이지를 나누지 않는다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · UserViewSet.list` | 완료 | V07, A06-400, A06-401 |

#### API-07 회원 승인·역할 변경·비활성화

```http
PATCH /api/users/{id}/
```

회원의 계정 상태와 역할을 변경한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-02 | S09 | JWT | 관리자 | app_user (R, U) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | 회원 번호 |
| `account_status` | string | N | `ACTIVE`, `INACTIVE` |
| `role` | string | N | `OPERATOR`, `ADMIN` |

```json
{
  "account_status": "ACTIVE",
  "role": "OPERATOR"
}
```

**응답** `200` 변경 완료. API-06의 회원 1건과 같은 형식

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 변경할 값 없음, 역할 없이 승인 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 회원 |
| 409 | `SELF_CHANGE_FORBIDDEN` | 본인 계정의 역할 변경 또는 비활성화 |

**처리 규칙**

- `account_status`와 `role` 중 하나 이상을 보낸다.
- 승인 시 승인자와 승인 시각을 기록한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `accounts · UserViewSet.partial_update` | 완료 | V04, V08, V30, A07-400, A07-401, A07-403, A07-404 |

### 4.3 사진 검사 및 당일 현황

#### API-08 사진 검사 접수

```http
POST /api/inspections/
```

사진을 검증·저장하고 추론 작업을 등록한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-01, FR-O-02 | S03 | JWT | 작업자 | ai_model (R), inspection_job (C, U), inference_event (C), detection_result (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `image` | file | Y | JPEG·PNG, 10MB 이하, 가로·세로 32~8000px |
| `request_id` | string | Y | 중복 요청 방지 키, 64자 이하 |

**응답** `202` 접수 완료. 결과는 API-09로 조회

```json
{
  "job_id": "4420586a-1d19-49af-9eda-2c8d10dc1046",
  "request_id": "test-001",
  "status": "PROCESSING",
  "created_at": "2026-12-18T02:53:22Z",
  "finished_at": null,
  "retry_of_job_id": null,
  "error_code": null,
  "message": null,
  "result": null
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 200 | - | 같은 `request_id`로 재전송. 기존 작업을 반환 |
| 201 | - | 동기 모드에서 검사 완료. API-09와 같은 형식 |
| 400 | `VALIDATION_ERROR`, `INVALID_IMAGE`, `FILE_TOO_LARGE` | 필수값 누락, 형식·해상도 오류, 용량 초과 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 409 | `REQUEST_CONFLICT` | 같은 `request_id`에 다른 사진 |
| 500 | - | 동기 모드에서 결과 저장 실패 (`SAVE_FAILED` 기록) |
| 503 | `NO_ACTIVE_MODEL` | 적용 중인 모델 없음. 작업을 만들지 않음 |
| 503 | `QUEUE_UNAVAILABLE` | 작업 큐(Redis) 연결 실패. 작업은 `FAILED`로 기록 |
| 503 | `AI_UNAVAILABLE`, `AI_RESPONSE_INVALID` | 동기 모드에서 AI 연결 실패 또는 응답 오류 |
| 504 | `AI_TIMEOUT` | 동기 모드에서 AI 응답 30초 초과 |

**처리 규칙**

- 요청 형식은 `multipart/form-data`이다.
- 비동기 모드에서는 AI 오류를 HTTP 오류로 반환하지 않고 작업에 `FAILED`와 `error_code`로 기록한다.
- 환경 변수 `INSPECTION_ASYNC`가 `true`이면 비동기(`202`), `false`이면 동기(`201`)로 동작한다.
- 사진 검사는 현황과 통계(S05, S06, S08)에 포함하지 않는다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.create` | 완료 | V09, V10, V11, V13, V14, V16, V26, A08-401, A08-403, A08-503, ASYNC-01, ASYNC-03 |

#### API-09 검사 상태·결과 조회

```http
GET /api/inspections/{id}/
```

본인 사진 검사 1건의 상태와 결과를 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-02, FR-O-03, FR-O-05 | S03 | JWT | 작업자 본인 | inspection_job (R, U), inference_event (R), detection_result (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | `job_id` |

**응답** `200` 조회 성공. `FAILED`도 `200`으로 응답

```json
{
  "job_id": "4420586a-1d19-49af-9eda-2c8d10dc1046",
  "request_id": "test-001",
  "status": "SUCCESS",
  "created_at": "2026-12-18T02:53:22Z",
  "finished_at": "2026-12-18T02:53:24Z",
  "retry_of_job_id": null,
  "error_code": null,
  "message": null,
  "result": {
    "event_id": "9b1c6c1e-6f0e-4a52-8a51-0d7f3a1f2c11",
    "ai_decision": "NG",
    "reasons": ["FOREIGN_OBJECT"],
    "model_version": "v1",
    "rule_version": "r1",
    "image_url": "/api/inspections/4420586a-1d19-49af-9eda-2c8d10dc1046/image/",
    "image_width": 4032,
    "image_height": 3024,
    "detection_count": 1,
    "detections": [
      {
        "detection_index": 0,
        "class_id": 2,
        "class_label": "branch",
        "confidence": 0.94,
        "bbox": [3438, 1583, 3670, 1803]
      }
    ]
  }
}
```

| 필드 | 설명 |
| --- | --- |
| `status` | `PROCESSING`, `SUCCESS`, `FAILED` |
| `error_code` | `FAILED`일 때 실패 원인. [3.3](#33-작업-실패-코드) 참조 |
| `result` | `SUCCESS`가 아니면 `null` |
| `result.reasons` | 판정 사유. `FOREIGN_OBJECT`, `LOW_CONFIDENCE`, `INPUT_INVALID` |
| `detections[].bbox` | 원본 이미지 기준 픽셀 좌표 `[x1, y1, x2, y2]` |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 검사 또는 다른 작업자의 검사 |

**처리 규칙**

- 접수 후 화면이 1초마다 최대 90회 조회한다.
- 2분 넘게 `PROCESSING`이면 조회 시 `FAILED`(`INTERRUPTED`)로 정리한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.retrieve` | 완료 | V12, V20, V29, A09-200, A09-401, A09-403, ASYNC-02 |

#### API-10 최근 본인 검사 조회

```http
GET /api/inspections/current/
```

본인의 당일(KST) 사진 검사 중 가장 최근 1건을 조회한다. 화면 새로고침 시 복원에 사용한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-05 | S03 | JWT | 작업자 | inspection_job (R, U), inference_event (R), detection_result (R) |

**요청**

파라미터와 본문 없음

**응답** `200` 조회 성공

```json
{
  "job": null
}
```

| 필드 | 설명 |
| --- | --- |
| `job` | 당일 검사가 없으면 `null`, 있으면 API-09와 같은 형식 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.current` | 완료 | V20, A10-401, A10-403 |

#### API-11 당일 검사 현황

```http
GET /api/inspections/today/
```

본인의 당일(KST) 실시간 검사 건수를 판정별로 집계한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-06 | S05 | JWT | 작업자 | inference_event (R), live_session (R) |

**요청**

파라미터와 본문 없음

**응답** `200` 조회 성공

```json
{
  "date": "2026-12-16",
  "timezone": "Asia/Seoul",
  "total": 0,
  "ok": 0,
  "ng": 0,
  "unknown": 0,
  "failed": null,
  "in_progress": null,
  "as_of": "2026-12-16T08:36:29Z"
}
```

| 필드 | 설명 |
| --- | --- |
| `total` | `ok + ng + unknown`. 프레임 1장 = 1건 |
| `failed`, `in_progress` | 실시간 검사에 저장되는 값이 없어 `null`. 화면은 `-` 표시 |
| `as_of` | 조회 시각 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 사진 검사는 집계하지 않는다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.today` | 완료 | V21, V22, A11-401, A11-403 |

#### API-12 재검사

```http
POST /api/inspections/{id}/retry/
```

실패한 검사를 같은 사진으로 다시 검사한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-05 | S03 | JWT | 작업자 본인 | ai_model (R), inspection_job (C, R, U), inference_event (C), detection_result (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | 원래 `job_id` |
| `request_id` | string | Y | 새 값, 64자 이하 |

```json
{
  "request_id": "req-002"
}
```

**응답** `202` 접수 완료. API-08과 같은 형식이며 `retry_of_job_id`에 원래 작업 번호 포함

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 200 | - | 같은 `request_id`로 재전송. 기존 재검사를 반환 |
| 201 | - | 동기 모드에서 검사 완료 |
| 400 | `VALIDATION_ERROR` | `request_id` 누락 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 검사 또는 다른 작업자의 검사 |
| 409 | `JOB_NOT_FAILED` | `FAILED`가 아닌 검사 |
| 409 | `REQUEST_CONFLICT` | 다른 검사에 사용한 `request_id` |
| 500 | - | 동기 모드에서 결과 저장 실패 (`SAVE_FAILED` 기록) |
| 503 | `NO_ACTIVE_MODEL`, `QUEUE_UNAVAILABLE` | 적용 중인 모델 없음, 작업 큐 연결 실패 |
| 503 | `AI_UNAVAILABLE`, `AI_RESPONSE_INVALID` | 동기 모드에서 AI 연결 실패 또는 응답 오류 |
| 504 | `AI_TIMEOUT` | 동기 모드에서 AI 응답 30초 초과 |

**처리 규칙**

- 원래 작업은 변경하지 않고 새 작업을 생성한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.retry` | 완료 | V17, V18, A12-200, A12-401, A12-403, A12-404, A12-503, A12-504 |

#### API-13 AI 추론

```http
POST /predict
```

이미지를 추론해 검출 목록을 반환한다. 판정은 하지 않는다. API-08, 12, 19의 워커가 호출한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-02, FR-O-04 | 내부 | X-Service-Key | 내부 전용 | 없음 |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `X-Service-Key` | header | Y | 서버 간 인증 키 |
| `image` | file | Y | 사진 또는 프레임 |
| `job_id` | string | Y | 사진 검사는 `job_id`, 실시간 검사는 `event_id` |
| `request_id` | string | Y | 요청 추적 ID |
| `model_key` | string | Y | 모델 이름 |
| `model_version` | string | Y | 추론에 사용할 모델 버전 |

**응답** `200` 추론 성공

```json
{
  "schema_version": "1",
  "job_id": "…",
  "request_id": "req-001",
  "model_key": "kimchi",
  "model_version": "v1",
  "image_width": 640,
  "image_height": 480,
  "input_valid": true,
  "detections": [
    {"class_id": 3, "confidence": 0.8, "bbox": [10, 20, 40, 60]}
  ],
  "inference_ms": 30
}
```

| 필드 | 설명 |
| --- | --- |
| `input_valid` | `false`이면 UNKNOWN으로 판정 |
| `detections` | 검출이 없으면 빈 배열 |
| `inference_ms` | 추론 소요 시간(ms) |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | - | 이미지로 열 수 없는 파일 |
| 401 | - | 서비스 키 오류 |
| 409 | - | 요청한 모델 버전의 가중치 없음 |
| 503 | - | 모델 미적재 |

**처리 규칙**

- 요청 형식은 `multipart/form-data`이다.
- 제한 시간은 30초이며 자동 재시도하지 않는다.
- 응답의 모델 버전, 클래스 번호, 신뢰도, 박스 범위는 Django가 검증한다. 어긋나면 `AI_RESPONSE_INVALID`로 처리한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `ai-server/main.py · predict` | 수정 필요: 요청한 모델 버전의 가중치 적재 | V19, V25, V26, V27, A13-200, A13-400, A13-401, A13-409, A13-503 |

#### API-14 AI 상태 확인

```http
GET /health
```

AI 서버에 모델이 적재되어 있는지 확인한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-04 | 내부 | 없음 | 내부 전용 | 없음 |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `model_key` | query | N | 확인할 모델 이름 |
| `model_version` | query | N | 확인할 모델 버전 |

**응답** `200` 모델 적재됨

```json
{
  "status": "ok",
  "model_key": "kimchi",
  "model_version": "v1"
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 503 | - | 모델 미적재 또는 지정한 모델 적재 불가 |

**처리 규칙**

- 모델을 지정하면 해당 모델을 적재할 수 있는지 확인한다. 모델 교체(API-29)에서 사용한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `ai-server/main.py · health` | 수정 필요: 모델 지정 확인 추가 | V24, A13-503 |

#### API-15 원본 사진 조회

```http
GET /api/inspections/{id}/image/
```

본인 사진 검사의 원본 이미지를 반환한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-03 | S03 | JWT | 작업자 본인 | inspection_job (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | `job_id` |

**응답** `200` 이미지 바이너리 (`image/jpeg` 또는 `image/png`)

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 검사 또는 다른 작업자의 검사 |

**처리 규칙**

- `media/` 폴더는 공개 URL로 제공하지 않는다. 화면이 토큰을 붙여 요청한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · InspectionViewSet.image` | 완료 | V10, V12, A15-401, A15-403 |

### 4.4 실시간 검사

#### API-16 카메라 목록 조회

```http
GET /api/devices/
```

등록된 카메라의 표시명, 설정 상태, 최근 연결 시각을 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-D-01, FR-O-07 | S04, S07 | JWT | 작업자, 관리자 | device (R), live_session (R) |

**요청**

파라미터와 본문 없음

**응답** `200` 조회 성공

```json
{
  "results": [
    {
      "id": 1,
      "camera_ref": "CAM-01",
      "display_ref": "1번 라인 카메라",
      "config_status": "READY",
      "last_connected_at": "2026-12-22T01:00:00Z",
      "in_use": false
    }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `config_status` | `READY` 설정 완료, `NOT_READY` 미완료 |
| `in_use` | 진행 중인 세션이 있으면 `true` |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 연결 주소와 비밀번호는 응답에 포함하지 않는다.
- 카메라 등록은 관리자 페이지 또는 초기 데이터로 한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · DeviceViewSet.list` | 완료 | A16-200, A16-401 |

#### API-17 실시간 세션 시작

```http
POST /api/live-sessions/
```

선택한 카메라와 적용 중인 모델로 세션을 시작한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-07 | S04 | JWT | 작업자 | ai_model (R), device (R, U), live_session (C, U) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `device_id` | integer | Y | 카메라 번호 |

```json
{
  "device_id": 1
}
```

**응답** `201` 세션 생성

```json
{
  "session_id": 12,
  "device_id": 1,
  "ai_model": {"id": 1, "model_version": "v1"},
  "status": "RUNNING",
  "camera_status": "CONNECTED",
  "started_at": "2026-12-22T01:10:00Z",
  "ended_at": null
}
```

| 필드 | 설명 |
| --- | --- |
| `started_at` | 런타임 계산 기준 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | `device_id` 누락 또는 없는 카메라 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 409 | `SESSION_RUNNING` | 해당 카메라 또는 본인에게 진행 중인 세션 있음 |
| 503 | `NO_ACTIVE_MODEL` | 적용 중인 모델 없음 |

**처리 규칙**

- 2분 넘게 결과가 없는 끊긴 세션은 `ENDED`로 정리한 뒤 시작한다.
- 시작하면 `device.last_connected_at`을 갱신한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · LiveSessionViewSet.create` | 완료 | A17-201, A17-400, A17-403, A17-409 |

#### API-18 최근 세션·결과 조회

```http
GET /api/live-sessions/current/
```

본인의 가장 최근 세션과 마지막 추론 결과, 마지막 NG 결과를 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-07, FR-O-08, FR-O-09 | S04 | JWT | 작업자 | live_session (R), inference_event (R), detection_result (R) |

**요청**

파라미터와 본문 없음

**응답** `200` 조회 성공

```json
{
  "session": {
    "session_id": 12,
    "device_id": 1,
    "ai_model": {"id": 1, "model_version": "v1"},
    "status": "RUNNING",
    "camera_status": "CONNECTED",
    "started_at": "2026-12-22T01:10:00Z",
    "ended_at": null
  },
  "latest_event": {
    "event_id": "…",
    "occurred_at": "2026-12-22T01:10:05Z",
    "ai_decision": "NG",
    "detection_count": 1,
    "detections": [
      {"detection_index": 0, "class_label": "branch", "confidence": 0.91, "bbox": [120, 80, 180, 140]}
    ],
    "result_ref": "live/12/….jpg"
  },
  "latest_ng": {},
  "server_time": "2026-12-22T01:15:00Z"
}
```

| 필드 | 설명 |
| --- | --- |
| `session` | 진행 중인 세션이 없으면 가장 최근에 끝난 세션. 세션이 없으면 `null` |
| `latest_event` | 마지막 추론 결과. 없으면 `null` |
| `latest_ng` | 마지막 NG 결과. `latest_event`와 같은 형식, 없으면 `null` |
| `result_ref` | NG 증빙 이미지 저장 위치. NG가 아니면 `null` |
| `server_time` | 런타임 계산용. 런타임 = `server_time − started_at` |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 검사 중에는 화면이 1초마다 조회하고, 새로고침 시 상태 복원에도 사용한다.
- 화면은 `event_id`가 바뀐 경우에만 박스와 NG 알림을 갱신한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · LiveSessionViewSet.current` | 완료 | A18-200, A18-200-2 |

#### API-19 실시간 프레임 접수

```http
POST /api/live-sessions/{id}/frames/
```

프레임 1장을 작업 큐에 등록한다. 추론과 저장은 워커가 처리한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-08, FR-O-09 | S04 | JWT | 세션을 시작한 작업자 | live_session (R), ai_model (R), inference_event (C), detection_result (C) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | `session_id` |
| `image` | file | Y | JPEG 프레임 |
| `captured_at` | datetime | Y | 촬영 시각 (ISO 8601 UTC) |

**응답** `202` 접수 완료. 결과는 API-18로 조회

```json
{
  "event_id": "…",
  "session_id": 12,
  "status": "ACCEPTED",
  "captured_at": "2026-12-22T01:10:05Z"
}
```

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR`, `INVALID_IMAGE` | 필수값 누락, 이미지 형식 오류 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 세션 또는 다른 작업자의 세션 |
| 409 | `SESSION_NOT_RUNNING` | 종료된 세션 |
| 503 | `QUEUE_UNAVAILABLE` | 작업 큐(Redis) 연결 실패 |

**처리 규칙**

- 요청 형식은 `multipart/form-data`이다.
- 전송 간격은 5초이며 설정값으로 관리한다.
- 프레임 1장은 박스 수와 관계없이 검사 1건이다. `source_mode = LIVE`, `job_id = NULL`로 저장한다.
- NG 프레임만 이미지를 저장하고 `result_ref`에 위치를 기록한다.
- NG가 발생해도 세션은 `RUNNING`을 유지한다.
- AI 서버 오류나 시간 초과가 발생하면 결과를 저장하지 않고 다음 프레임을 처리한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · LiveSessionViewSet.frames` | 완료 | A19-202, A19-202-2, A19-NG, A19-404, A19-409, A19-503 |

#### API-20 실시간 세션 종료

```http
POST /api/live-sessions/{id}/end/
```

세션을 종료하고 종료 시각을 기록한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-07 | S04 | JWT | 세션을 시작한 작업자 | live_session (U) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | `session_id` |

**응답** `200` 종료 완료

```json
{
  "session_id": 12,
  "status": "ENDED",
  "started_at": "2026-12-22T01:10:00Z",
  "ended_at": "2026-12-22T01:40:00Z",
  "runtime_sec": 1800
}
```

| 필드 | 설명 |
| --- | --- |
| `runtime_sec` | `ended_at − started_at`. DB에 저장하지 않음 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 세션 또는 다른 작업자의 세션 |
| 409 | `SESSION_ALREADY_ENDED` | 이미 종료된 세션 |

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · LiveSessionViewSet.end` | 완료 | A20-200, A20-409 |

#### API-21 카메라 상태 변경·재연결

```http
PATCH /api/live-sessions/{id}/camera-status/
```

카메라 연결 상태를 저장한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-O-07 | S04 | JWT | 세션을 시작한 작업자 | live_session (U), device (U) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | `session_id` |
| `camera_status` | string | Y | `CONNECTED`, `DISCONNECTED` |

```json
{
  "camera_status": "CONNECTED"
}
```

**응답** `200` 변경 완료

```json
{
  "session_id": 12,
  "camera_status": "CONNECTED",
  "status": "RUNNING"
}
```

| 필드 | 설명 |
| --- | --- |
| `camera_status` | `CONNECTED` 초록, `DISCONNECTED` 빨강 상태등 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 허용하지 않는 값 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 세션 또는 다른 작업자의 세션 |
| 409 | `SESSION_NOT_RUNNING` | 종료된 세션 |

**처리 규칙**

- `CONNECTED`로 변경하면 `device.last_connected_at`을 갱신한다.
- 영상, AI, 저장, 서버 연결 상태는 화면에서만 표시하고 저장하지 않는다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `inspections · LiveSessionViewSet.camera_status` | 완료 | A21-200, A21-200-2, A21-400 |

### 4.5 품질 현황

#### API-22 현황 조회

```http
GET /api/dashboard/daily/
```

선택한 날짜의 품질 지표를 데이터 마트에서 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-03 | S06 | JWT | 관리자 | mart_daily (R), mart_defect_daily (R), pipeline_run (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `date` | query | N | `YYYY-MM-DD`. 기본값은 KST 오늘 |

**응답** `200` 조회 성공

```json
{
  "date": "2026-12-22",
  "cutoff_at": "2026-12-22T00:58:00Z",
  "is_latest": false,
  "total": 118,
  "ok": 100,
  "ng": 15,
  "unknown": 3,
  "failed": null,
  "ng_rate": 13.0,
  "ng_rate_7d": [
    {"date": "2026-12-16", "ng_rate": 10.5}
  ],
  "defects": [
    {"class_label": "branch", "box_count": 21}
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `cutoff_at` | 집계 기준 시각 |
| `is_latest` | `cutoff_at`이 선택한 날짜(KST)의 종료 이후이면 `true` |
| `total` | `ok + ng + unknown` |
| `failed` | 실시간 검사에 저장되는 값이 없어 `null` |
| `ng_rate` | `ng ÷ (ok + ng) × 100`. 분모가 0이면 `null` |
| `ng_rate_7d` | 선택한 날짜를 포함한 최근 7일 |
| `defects[].box_count` | 이물 유형별 검출 박스 수 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 날짜 형식 오류 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 운영 테이블을 직접 집계하지 않는다.
- 마트에 없는 날짜의 지표는 0이 아니라 `null`로 반환한다. 화면은 "확인 불가"로 표시한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `DashboardView.get` | 완료 | A22-200, A22-400, A22-403 |

### 4.6 데이터 집계

#### API-23 집계 실행

```http
POST /api/pipeline-runs/
```

선택한 기간의 집계를 시작한다. Bronze, Silver, Gold, 마트 게시는 워커가 처리한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-D-02 | S07 | JWT | 관리자 | pipeline_run (C, U), ai_model (R), inference_event (R), detection_result (R), mart_daily (C, D), mart_defect_daily (C, D) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `scope.date_from` | date | Y | 시작 날짜 (KST) |
| `scope.date_to` | date | Y | 종료 날짜 (KST) |

```json
{
  "scope": {
    "date_from": "2026-12-16",
    "date_to": "2026-12-22"
  }
}
```

**응답** `202` 실행 접수. 진행 상태는 API-25로 조회

```json
{
  "run_id": "a1b2…",
  "status": "RUNNING",
  "scope": {
    "date_from": "2026-12-16",
    "date_to": "2026-12-22",
    "source_mode": "LIVE"
  },
  "cutoff_at": "2026-12-22T00:58:00Z",
  "started_at": "2026-12-22T01:00:00Z"
}
```

| 필드 | 설명 |
| --- | --- |
| `cutoff_at` | 실행 시각 − 2분 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | 날짜 누락 또는 형식 오류 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 409 | `RUN_IN_PROGRESS` | 실행 중인 집계 있음 |
| 503 | `QUEUE_UNAVAILABLE` | 작업 큐(Redis) 연결 실패. 실행은 `FAILED`로 기록 |

**처리 규칙**

- 실시간 검사만 집계한다. 서버가 `scope`에 `source_mode = LIVE`를 추가한다.
- 30분 넘게 `RUNNING`인 실행은 `FAILED`(`INTERRUPTED`)로 정리하고 새로 실행한다.
- 성공하면 선택한 기간의 마트 행만 교체한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `PipelineRunViewSet.create` | 완료 | A23-202, A23-403, A23-409 |

#### API-24 실행 이력·게시 상태 조회

```http
GET /api/pipeline-runs/
```

실행 목록을 최신순으로 조회하고 최근 성공한 게시 결과를 함께 반환한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-D-03, FR-D-04 | S07 | JWT | 관리자 | pipeline_run (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `status` | query | N | `RUNNING`, `SUCCESS`, `FAILED` |

**응답** `200` 조회 성공

```json
{
  "latest_success": {
    "run_id": "…",
    "cutoff_at": "…",
    "output_dir": "warehouse/…",
    "row_count": 14
  },
  "results": [
    {
      "run_id": "…",
      "status": "FAILED",
      "error_code": "SILVER_REQUIRED_NULL",
      "started_at": "…",
      "ended_at": "…",
      "retry_of_run_id": null
    }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `latest_success` | S06에 반영된 게시 결과 |
| `retry_of_run_id` | 원래 실행의 `run_id`(UUID) |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `PipelineRunViewSet.list` | 완료 | A24-200 |

#### API-25 실행 상세 조회

```http
GET /api/pipeline-runs/{run_id}/
```

실행 1건의 단계별 상태와 건수, 품질 보고를 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-D-03 | S07 | JWT | 관리자 | pipeline_run (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `run_id` | path | Y | 실행 ID |

**응답** `200` 조회 성공

```json
{
  "run_id": "…",
  "status": "SUCCESS",
  "error_code": null,
  "checkpoint": {
    "bronze": {"status": "SUCCESS", "in": 120, "out": 120, "error": null},
    "silver": {"status": "SUCCESS", "in": 120, "out": 118, "excluded": 2, "error": null},
    "gold": {},
    "publish": {}
  },
  "quality": {
    "source": 120,
    "clean": 118,
    "excluded": 2,
    "dead_letter": 2,
    "matched": true
  },
  "report_path": "…"
}
```

| 필드 | 설명 |
| --- | --- |
| `checkpoint` | 단계별 상태와 입력·출력·제외 건수. `gold`, `publish`도 같은 형식 |
| `quality.matched` | 원천 = 정제 + 제외이면 `true` |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 실행 |

**처리 규칙**

- 실행 중이면 화면이 3초마다 다시 조회한다.
- 원천과 정제 + 제외 건수가 다르면 게시하지 않는다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `PipelineRunViewSet.retrieve` | 완료 | A25-200, A25-404 |

#### API-26 집계 재처리

```http
POST /api/pipeline-runs/{run_id}/retry/
```

실패한 실행을 실패한 단계부터 새 실행으로 다시 처리한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-D-04 | S07 | JWT | 관리자 | pipeline_run (C, R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `run_id` | path | Y | 원래 실행 ID |

**응답** `202` 재처리 접수

```json
{
  "run_id": "…",
  "retry_of_run_id": "…",
  "status": "RUNNING"
}
```

| 필드 | 설명 |
| --- | --- |
| `run_id` | 새 실행 ID |
| `retry_of_run_id` | 원래 실행 ID |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 실행 |
| 409 | `RUN_NOT_FAILED` | `FAILED`가 아닌 실행 |
| 409 | `RUN_IN_PROGRESS` | 실행 중인 집계 있음 |
| 503 | `QUEUE_UNAVAILABLE` | 작업 큐(Redis) 연결 실패. 새 실행은 `FAILED`로 기록 |

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `PipelineRunViewSet.retry` | 완료 | A26-202, A26-409 |

### 4.7 AI 모델 관리

#### API-27 AI 모델 목록 조회

```http
GET /api/models/
```

모델 버전별 적용 상태와 운영 검사 수를 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-04 | S08 | JWT | 관리자 | ai_model (R), inference_event (R) |

**요청**

파라미터와 본문 없음

**응답** `200` 조회 성공

```json
{
  "results": [
    {
      "id": 1,
      "model_key": "kimchi",
      "model_version": "v1",
      "state": "ACTIVE",
      "training_info": {"dataset": "v1"},
      "inspection_count": 316,
      "applied_at": "2026-12-18T00:00:00Z"
    }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `state` | 계산값. `is_active = true`이면 `ACTIVE`(적용 중), `applied_at`이 있고 `false`이면 `PREVIOUS`(이전), `applied_at`이 없으면 `CANDIDATE`(후보) |
| `inspection_count` | 실시간 검사 결과 수. 사진 검사 제외 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `AiModelViewSet.list` | 완료 | A27-200, A27-403 |

#### API-28 버전별 판정 분포 조회

```http
GET /api/models/distribution/
```

최근 기간의 모델 버전별 실시간 검사 판정 건수를 조회한다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-04 | S08 | JWT | 관리자 | ai_model (R), inference_event (R) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `days` | query | N | 조회 기간(일). 기본값 30 |

**응답** `200` 조회 성공

```json
{
  "days": 30,
  "results": [
    {
      "model_version": "v1",
      "total": 316,
      "ok": 280,
      "ng": 30,
      "unknown": 6,
      "failed": null,
      "unknown_rate": 1.9
    }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `total` | `ok + ng + unknown` |
| `unknown_rate` | `unknown ÷ total × 100` |
| `failed` | 실시간 검사에 저장되는 값이 없어 `null` |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 400 | `VALIDATION_ERROR` | `days` 형식 오류 |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |

**처리 규칙**

- 정확도가 아니라 운영 추세를 확인하는 지표이다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `AiModelViewSet.distribution` | 완료 | A28-200, A28-400 |

#### API-29 모델 활성화·되돌리기

```http
POST /api/models/{id}/activate/
```

후보 모델을 적용하거나 이전 버전으로 되돌린다.

| 기능 ID | 화면 | 인증 | 권한 | 테이블 |
| --- | --- | --- | --- | --- |
| FR-A-05 | S08 | JWT | 관리자 | ai_model (U), live_session (R, U) |

**요청**

| 이름 | 형식 | 필수 | 설명 |
| --- | --- | --- | --- |
| `id` | path | Y | 적용할 모델 번호 |

**응답** `200` 교체 완료

```json
{
  "id": 2,
  "model_version": "v2",
  "state": "ACTIVE",
  "applied_at": "2026-12-22T02:00:00Z",
  "previous": {"id": 1, "state": "PREVIOUS"}
}
```

| 필드 | 설명 |
| --- | --- |
| `previous` | 교체 전 적용 중이던 모델 |

**그 외 응답**

| HTTP | error_code | 조건 |
| --- | --- | --- |
| 401 | `TOKEN_INVALID` | access 토큰 없음, 만료, 위조 |
| 403 | `ACCOUNT_PENDING`, `ACCOUNT_INACTIVE`, `PERMISSION_DENIED` | 비활성 계정 또는 역할 불일치 |
| 404 | `NOT_FOUND` | 없는 모델 |
| 409 | `SESSION_RUNNING` | 실시간 세션 진행 중 |
| 503 | `MODEL_NOT_LOADED` | AI 서버에 대상 모델 적재 불가 |

**처리 규칙**

- AI 서버(API-14)에서 대상 모델을 적재할 수 있는지 먼저 확인한다.
- 기존 모델 해제와 새 모델 적용은 하나의 트랜잭션으로 처리한다. 실패하면 기존 모델을 유지한다.
- 2분 넘게 끊긴 세션은 `ENDED`로 정리한 뒤 확인한다.

| 구현 위치 | 구현 상태 | 테스트 ID |
| --- | --- | --- |
| `AiModelViewSet.activate` | 예정 | A29-200, A29-200-2, A29-404, A29-409, A29-503 |

---

## 5. 변경 이력

| 버전 | 일자 | 변경 내용 |
| --- | --- | --- |
| v1.0 | 2026-12-23 | 최초 작성 (설계산출물 시트 확정본 기준) |
| v1.1 | 2026-12-23 | 구현 현황 갱신: API-01, 06, 07, 08, 09, 10, 12 완료 |
| v1.2 | 2026-12-23 | 구현 현황 갱신: API-11, 16~21 완료 |
| v1.3 | 2026-12-31 | 구현 현황 갱신: API-22~28 완료 |
