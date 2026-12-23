# 02. ERD

| 항목 | 내용 |
| --- | --- |
| 프로젝트 | 조각김치 AI 이물검사 시스템 |
| 문서 버전 | v1.0 |
| 작성일 | 2026-12-23 |
| 문서 목적 | 논리·물리 ERD, 테이블 관계, Lakehouse와 Data Mart 관계 정의 |
| 설계 원본 | [02. 설계산출물 (Google Sheets)](https://docs.google.com/spreadsheets/d/1lmReX_Pj8o9dGtlHt9lbvfaSdjkcYarCk_cqQI-3d2c/edit) |
| 관련 문서 | [01. 기능정의서](01_기능정의서.md) · [03. 테이블명세서](03_테이블명세서.md) · [04. API명세서](04_API명세서.md) · [05. 화면설계서](05_화면설계서.md) · [06. 실행검증및연결도](06_실행검증및연결도.md) |

## 목차

- [1. 개요](#1-개요)
  - [1.1 테이블 구성](#11-테이블-구성)
  - [1.2 논리 ERD와 물리 ERD](#12-논리-erd와-물리-erd)
- [2. 논리 ERD](#2-논리-erd)
- [3. 물리 ERD](#3-물리-erd)
- [4. 관계 정의](#4-관계-정의)
- [5. 검사 경로](#5-검사-경로)
- [6. Lakehouse 및 Data Mart](#6-lakehouse-및-data-mart)
  - [6.1 데이터 흐름](#61-데이터-흐름)
  - [6.2 저장 구조](#62-저장-구조)
  - [6.3 Data Mart](#63-data-mart)
- [7. 주요 설계 결정](#7-주요-설계-결정)
- [8. 변경 이력](#8-변경-이력)

---

## 1. 개요

| 항목 | 값 |
| --- | --- |
| DBMS | PostgreSQL 16 |
| 데이터베이스명 | `kimchi_db` |
| 테이블 | 12개 (업무 10, 인증 토큰 2) |
| 컬럼 | 120개 |
| 외래키 | 16개 |
| ORM | Django ORM (`DEFAULT_AUTO_FIELD = BigAutoField`) |
| 시각 저장 | `timestamptz`, UTC 저장. 화면과 날짜 집계는 KST로 변환 |

컬럼별 자료형과 제약조건은 [03. 테이블명세서](03_테이블명세서.md)에 정의한다.

### 1.1 테이블 구성

| 구분 | 수량 | 대상 |
| --- | --- | --- |
| 기준 정보 | 3 | `app_user`, `ai_model`, `device` |
| 검사·추론 | 3 | `inspection_job`, `inference_event`, `detection_result` |
| 실시간 세션 | 1 | `live_session` |
| 집계 실행 | 1 | `pipeline_run` |
| 데이터 마트 | 2 | `mart_daily`, `mart_defect_daily` |
| 인증 토큰 | 2 | `token_blacklist_outstandingtoken`, `token_blacklist_blacklistedtoken` (SimpleJWT 자동 생성) |

### 1.2 논리 ERD와 물리 ERD

| 구분 | 논리 ERD | 물리 ERD |
| --- | --- | --- |
| 목적 | 화면에서 다루는 데이터와 관계 확인 | 실제 PostgreSQL 구조 확인 |
| 테이블 | 10개 | 12개 (인증 토큰 2개 포함) |
| 컬럼 | 화면과 업무에 쓰는 컬럼 | 전체 120개 |
| 관계 | 11개 | 16개 (시스템용 관계 5개 포함) |

---

## 2. 논리 ERD

![논리 ERD](images/logical_erd.png)

- 편집 원본: [Lucidchart 논리 ERD](https://lucid.app/lucidchart/4b18d931-20c8-4edc-afb1-22766b8b7279/edit)
- 표기: `||` 꼭 1개, `O|` 없거나 1개, `O<` 0개 이상

---

## 3. 물리 ERD

![물리 ERD](images/physical_erd.png)

Django가 자동 생성하는 관리용 테이블(`auth_*`, `django_*`, `app_user_groups`, `app_user_user_permissions`)은 업무에 사용하지 않으므로 생략한다.

---

## 4. 관계 정의

| 관계 | 부모 | 자식 | FK | 부모 : 자식 | 설정 근거 | 화면 |
| --- | --- | --- | --- | --- | --- | --- |
| R01 | `app_user` | `inspection_job` | `user_id` | 1 : 0..N | 회원 1명이 사진 검사를 여러 번 요청한다 | S03 |
| R02 | `app_user` | `live_session` | `user_id` | 1 : 0..N | 작업자 1명이 실시간 세션을 여러 번 시작한다. 진행 중인 세션은 1개만 허용한다 | S04, S05 |
| R03 | `ai_model` | `inspection_job` | `ai_model_id` | 1 : 0..N | 검사에 사용한 모델을 요청마다 기록한다 | S03 |
| R04 | `ai_model` | `live_session` | `ai_model_id` | 1 : 0..N | 세션 시작 시점에 적용 중이던 모델을 기록한다 | S04, S08 |
| R05 | `device` | `live_session` | `device_id` | 1 : 0..N | 카메라 1대를 여러 세션에서 사용한다. 카메라별 진행 중인 세션은 1개만 허용한다 | S04, S07 |
| R06 | `inspection_job` | `inference_event` | `job_id` | 0..1 : 0..1 | 사진 검사 1건의 결과는 최대 1개이다. 실패한 검사는 결과가 없고, 실시간 결과는 작업 번호가 없다 | S03 |
| R07 | `live_session` | `inference_event` | `session_id` | 0..1 : 0..N | 세션 1개에 프레임 결과가 여러 개 쌓인다. 사진 결과는 세션 번호가 없다 | S04 |
| R08 | `inference_event` | `detection_result` | `event_id` | 1 : 0..N | 검사 1건에 박스가 0개 이상이다 | S03, S04 |
| R09 | `pipeline_run` | `pipeline_run` | `retry_of_run_id` | 0..1 : 0..N | 재처리 실행이 원래 실행을 가리킨다 (자기 참조) | S07 |
| R10 | `pipeline_run` | `mart_daily` | `run_id` | 1 : 0..N | 실행 1회가 날짜별 검사 건수를 게시한다 | S06, S07 |
| R11 | `pipeline_run` | `mart_defect_daily` | `run_id` | 1 : 0..N | 실행 1회가 날짜 × 이물 유형별 박스 수를 게시한다 | S06, S07 |

> 데이터 마트는 검사 데이터를 집계한 값이므로 `inference_event`, `detection_result`와 FK로 연결하지 않는다. 게시한 실행만 `run_id`로 추적한다.

시스템용 관계 5개를 포함한 전체 외래키 16개는 [03. 테이블명세서](03_테이블명세서.md#41-외래키)에 정의한다.

---

## 5. 검사 경로

검사 경로는 두 갈래이며 결과는 `inference_event` 한 곳에 저장한다.

| 경로 | 흐름 | 용도 |
| --- | --- | --- |
| 실시간 검사 | `device` → `live_session` → `inference_event` → `detection_result` | 운영 검사. 현황·통계 집계 대상 |
| 사진 검사 | `inspection_job` → `inference_event` → `detection_result` | AI 모델 동작 확인. 통계 제외 |

---

## 6. Lakehouse 및 Data Mart

### 6.1 데이터 흐름

| 순서 | 단계 | 입력 | 출력 |
| --- | --- | --- | --- |
| 1 | Bronze (원본) | `inference_event`(LIVE), `detection_result`, `ai_model` | 원본 복사 파일 |
| 2 | Silver (정제) | Bronze | 정제 파일. 검증에 실패한 행은 Dead Letter로 분리 |
| 3 | Gold (집계) | Silver | 날짜별 집계 파일 |
| 4 | 마트 게시 | Gold | `mart_daily`, `mart_defect_daily` |
| 5 | 조회 | 마트 | S06 현황 화면 |

### 6.2 저장 구조

| 계층 | 원천 | 저장 경로 | 형식 | 처리 기준 |
| --- | --- | --- | --- | --- |
| Bronze | `inference_event`(LIVE), `detection_result`, `ai_model` | `warehouse/bronze/{source}/part-{pipeline_run.id}.jsonl` | JSONL | 직전 성공 실행의 `cutoff_at` < `recorded_at` ≤ 이번 `cutoff_at`인 결과와 그 박스만 추가 |
| Silver | Bronze | `warehouse/silver/{dataset}/part-{pipeline_run.id}.parquet` | Parquet | 키 중복 제거, UTC → KST 날짜 변환, 클래스 이름과 박스 수 검증 |
| Dead Letter | Silver 검증 실패 행 | `warehouse/dead_letter/{source}/part-{pipeline_run.id}.jsonl` | JSONL | 모르는 이물 유형, 박스 수 불일치 행을 격리하고 집계에서 제외 |
| Gold | Silver | `warehouse/gold/summary/part-{pipeline_run.id}.json` | JSON | 날짜(KST)별 판정 건수와 유형별 박스 수 집계. 원천 = 정제 + 제외일 때만 통과 |
| Mart | Gold | `mart_daily`, `mart_defect_daily` | PostgreSQL | 선택한 기간의 날짜 행만 교체. 다른 날짜는 유지 |
| 실행 기록 | 전체 단계 | `pipeline_run` | PostgreSQL | 실행 1회 = 1행. 상태, 기준 시각, 단계별 건수, 보고서 위치 기록 |

- `cutoff_at`은 실행 시각에서 2분을 뺀 값이다. 저장 중인 데이터가 누락되지 않도록 여유를 둔다.
- Bronze 1줄은 `schema_version`, `source_table`, `source_pk`, `extracted_at`(UTC), `pipeline_run_id`, `payload`로 구성한다.
- 사진 검사 결과, `inspection_job`, `app_user`, 토큰, 비밀번호, `artifact_ref`, 이미지 파일은 추출하지 않는다.
- Silver 필수값이 없으면 실행 전체를 `FAILED`로 처리하고 직전 게시 결과를 유지한다.
- `warehouse/`는 Git에 포함하지 않는다.

### 6.3 Data Mart

| Mart ID | 마트 | 분석 목적 | 원천 | 집계 단위 | 갱신 |
| --- | --- | --- | --- | --- | --- |
| M01 | `mart_daily` | 검사량, OK·NG·UNKNOWN 건수, NG 비율, 최근 7일 추이 | `inference_event` (LIVE) | 날짜(KST) | S07 [실행] 시 선택한 기간의 날짜만 교체 |
| M02 | `mart_defect_daily` | 이물 유형별 검출 수 | `detection_result`, `inference_event` (LIVE) | 날짜(KST) × 이물 유형 | M01과 동시 |

KPI 계산식과 마트 컬럼 매핑은 [03. 테이블명세서](03_테이블명세서.md#6-kpi-정의)에 정의한다.

---

## 7. 주요 설계 결정

| 항목 | 결정 | 근거 |
| --- | --- | --- |
| 결과 테이블 통합 | 사진과 실시간 결과를 `inference_event`에 함께 저장 | 판정 규칙과 박스 구조가 같아 저장·조회 로직을 공유한다 |
| 실시간 작업 엔티티 미생성 | 프레임마다 `inspection_job`을 만들지 않음 | 5초 간격 반복 요청이므로 세션이 상위 단위 역할을 한다 |
| 세션 이벤트 통합 | 별도 이벤트 엔티티 없이 `live_session`에 통합 | 일시정지·재개 기능이 없고 NG 이력은 `inference_event`로 확인할 수 있다 |
| 게시 기록 통합 | 게시 스냅샷 엔티티 없이 `pipeline_run`에 통합 | 실행 1회와 게시 1회가 1:1로 대응한다 |
| 런타임 미저장 | `ended_at − started_at`으로 계산 | 계산 가능한 값의 중복 저장을 피한다 |
| 비율 미저장 | NG 비율은 조회 시 계산 | 건수만 저장하면 기간별 재계산이 가능하다 |

---

## 8. 변경 이력

| 버전 | 일자 | 변경 내용 |
| --- | --- | --- |
| v1.0 | 2026-12-23 | 최초 작성 (설계산출물 시트 확정본 기준) |
