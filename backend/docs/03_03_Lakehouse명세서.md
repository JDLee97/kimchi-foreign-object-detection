# 03_03. Lakehouse 명세서 (Lakehouse Specification) — Bronze·Silver

## 0. 문서의 쓰임 (Purpose)

- 03 테이블명세서를 뒷받침하는 하위 문서
- 운영 DB 밖에 쌓는 분석용 데이터(Lakehouse)의 계층, 파일 형식, 검증 규칙을 정의 (DB 설계 가이드 3-1 Lakehouse)
- 실행 기록 테이블 `pipeline_run`: DB 테이블이라 03 테이블명세서 6절
- 기능 정의: 01 기능정의서 4절 FR-D-03·04
- 코드 연결: 06 실행검증및연결도 2절 FP20·21
- 배치 검증: 06 실행검증및연결도 3.3절 L01~L08

## 1. 범위와 흐름 (Scope and Flow)

- P0 범위: Bronze(원본 보존)와 Silver(정제)까지
- Gold: 집계 값을 담는 계층이라 사실상 Data Mart와 같음 → 만들지 않음 (03_02 KPI정의서 2절)
- ACID 테이블 포맷(Delta Lake 등)을 쓰지 않음 → "Lakehouse 최소형"이라 부름
- P0의 Silver: 통계 표시에 쓰지 않음, 운영 DB 집계와 같은지 대조하는 대사(5절)에 사용

- Bronze·Silver: DB 테이블이 아니라 파일
- ERD에는 들어가지 않지만, 어느 테이블의 데이터가 어느 파일로 가는지 정의 (ERD 쪽 그림: 02 ERD 4절)
- 자세한 명세: 2절부터

```text
운영 DB (SQLite)                        warehouse/ (파일)
┌───────────────────┐   추출    ┌──────────────────────────────┐   정제    ┌──────────────────────────────┐
│ inspection_job    │ ───────▶ │ bronze/raw_inspection (JSONL) │ ───┐     │ silver/clean_image_inspection │
│ inference_event   │ ───────▶ │ bronze/raw_inference  (JSONL) │ ───┼───▶ │   (Parquet, 1행 = Job 1건)     │
│ detection_result  │ ───────▶ │ bronze/raw_detection  (JSONL) │ ───┼───▶ │ silver/clean_detection        │
│ ai_model          │ ───────▶ │ bronze/raw_model      (JSONL) │ ───┘     │   (Parquet, 1행 = 이물 1개)    │
│ pipeline_run      │ ◀─ 실행 기록                                         └──────────────────────────────┘
└───────────────────┘                                                     Gold·Data Mart ✕
```

- app_user는 추출하지 않음
- 이유: 비밀번호 해시·연락처 같은 개인정보가 있고, P0의 대사에는 `user_id` 번호만 있으면 됨

## 2. 저장 위치 (Storage Layout)

```text
warehouse/
├── bronze/{source}/{run_id}/part-000.jsonl
├── silver/{dataset}/{run_id}/part-000.parquet
├── dead_letter/{run_id}/{source}.jsonl     ← 검증에 실패한 행
├── reports/{run_id}.json                   ← 품질 보고서
└── latest.json                             ← 마지막 성공 run_id (성공 때만 바꿈)
```

- 실행마다 run_id 폴더를 새로 만듦
- 이유: 같은 경로에 덮어쓰지 않으므로 실패한 실행이 직전 성공 결과를 망가뜨리지 않음
- 현재 쓰는 Silver: `latest.json`에 적힌 run_id 폴더
- `latest.json`은 모든 검증을 통과한 뒤에만 바꿈 (게시)
- 원본 사진: 복사하지 않고 `media/`에 그대로, Bronze에는 경로(`input_ref`)만 기록
- `warehouse/`: git에 올리지 않음 (`.gitignore`)

## 3. 원본 보존 계층 (Bronze) — JSONL

- 한 줄 = 원천 행 하나
- 저장 형태(envelope): 그 값(`payload`)에 출처 정보(스키마 버전·원천 테이블·PK·추출 시각·실행 ID)를 덧붙임

```json
{"schema_version": "1", "source_table": "inspection_job", "source_pk": "550e8400-…",
 "extracted_at": "2026-12-07T15:00:00Z", "run_id": "…", "payload": {"id": "550e8400-…", "user_id": 12, "status": "SUCCESS", "...": "..."}}
```

**payload 값의 형식**

- ORM으로 읽은 값을 Django `DjangoJSONEncoder`로 JSON 문자열로 직렬화
- UUID: 하이픈이 있는 36자 문자열 (DB에 저장된 하이픈 없는 32자가 아님), `source_pk`도 같은 형식
- 시각: ISO 8601 UTC (`2026-12-07T15:00:00Z` 꼴)
- JSON 컬럼(`reasons`, `bbox` 등): 문자열로 한 번 더 감싸지 않고 JSON 값 그대로
- 이유: 형식이 정해져 있어야 Silver 정제와 대사에서 같은 값을 같은 값으로 비교할 수 있음

| 소스명 (source) | 원천 테이블 (Source Table) | 대상 행 (Target Rows)  | 제외 컬럼 (Excluded Columns)   |
| --------------- | -------------------------- | ---------------------- | ------------------------------ |
| raw_inspection  | inspection_job             | created_at < cutoff_at | -                              |
| raw_inference   | inference_event            | 위 Job에 연결된 행     | -                              |
| raw_detection   | detection_result           | 위 Event에 연결된 행   | -                              |
| raw_model       | ai_model                   | 전체                   | `artifact_ref`(서버 내부 경로) |

- P0: 실행마다 기준 시각 전 데이터를 **전부** 다시 추출 (전체 재구축)
- 나중에 양이 많아지면 증분 추출로 바꿈
- 4개 원천은 하나의 읽기 트랜잭션에서 함께 읽음
- 이유: 서로 다른 순간에 읽으면 "Job은 SUCCESS인데 Event가 아직 안 보이는" 어긋남이 생김
- SQLite WAL 모드: 읽기 트랜잭션이 시작된 시점의 스냅샷을 끝까지 유지하고, 그동안 다른 쓰기도 막지 않음 (03 테이블명세서 8절)
- app_user는 추출하지 않음 (1절)

## 4. 정제 계층 (Silver) — Parquet

- **Parquet**: 열(컬럼) 단위로 저장하는 파일 형식
- 장점: 판정 컬럼만 읽어 셀 때처럼 일부 열만 필요할 때 빠르고, 압축도 잘 됨
- 단, Parquet로 저장한다고 저절로 정제되지는 않음 → 정제는 코드가 함

**clean_image_inspection** (1행 = 검사 요청 1건)

| 컬럼 (Column)               | 자료형 (Type)  | 산출 방법 (Derivation)                     |
| --------------------------- | -------------- | ------------------------------------------ |
| run_id                      | string         | 실행 ID                                    |
| job_id                      | string         | Job id                                     |
| user_id                     | int64          | -                                          |
| request_id                  | string         | -                                          |
| status                      | string         | -                                          |
| created_at_utc              | timestamp(UTC) | -                                          |
| kst_date                    | date           | created_at을 Asia/Seoul로 바꾼 날짜        |
| finished_at_utc             | timestamp(UTC) | NULL 가능                                  |
| ai_model_id                 | int64          | -                                          |
| model_version, rule_version | string         | raw_model과 조인 (Event가 있으면 Event 값) |
| event_id                    | string         | 없으면 NULL                                |
| ai_decision, final_decision | string         | 없으면 NULL, 두 값을 모두 보존             |
| detection_count             | int32          | 없으면 NULL                                |
| error_code                  | string         | -                                          |
| retry_of_job_id             | string         | -                                          |

- **clean_detection** (1행 = 이물 1개): run_id, event_id, job_id, detection_index, class_id, class_label, confidence, x_min, y_min, x_max, y_max (bbox를 4개 열로 펼침)

- **검증 규칙** — 검증에 실패한 행은 dead_letter로 보내고 보고서에 집계

| 규칙 (Rule)                                                      | 필수 (Required) | 실패 시 (On Failure) |
| ---------------------------------------------------------------- | --------------- | -------------------- |
| 키 중복 없음 (job_id, (event_id, detection_index))               | 예              | 실행 FAILED          |
| 허용값 (status, 판정)                                            | 예              | 실행 FAILED          |
| Event의 job_id가 Job에 있음, Detection의 event_id가 Event에 있음 | 예              | 실행 FAILED          |
| SUCCESS Job은 Event 정확히 1건, FAILED·처리 중 Job은 0건         | 예              | 실행 FAILED          |
| detection_count = 실제 Detection 수                              | 예              | 실행 FAILED          |
| bbox 좌표가 사진 크기 안                                         | 아니오          | 그 행만 dead_letter  |
| final_decision = COALESCE(human_decision, ai_decision)           | 예              | 실행 FAILED          |

- 검증 대상: Bronze에서 읽은 원천 값 그대로 (정제 전)
- 그래서 `detection_count` 비교는 Bronze의 Detection 줄 수로 함 → bbox 규칙으로 dead_letter에 간 행도 개수에 포함
- `final_decision` 규칙은 Silver에 없는 `human_decision`이 필요하므로 Bronze `raw_inference`에서 검증
- 위 규칙은 운영 DB의 제약이 이미 막는 것들
- 그래도 다시 보는 이유: Silver는 "DB 밖에서도 믿을 수 있는 사본"이어야 함
- 효과: 마이그레이션에서 DB 제약이 빠져도 이 검증에서 발견됨

## 5. 대사 (Reconciliation)

| 순서 (Order) | 할 일 (Action)                                                                                          |
| ------------ | ------------------------------------------------------------------------------------------------------- |
| 1            | 3절의 읽기 트랜잭션 안에서 03_02 1절의 집계 SQL을 (user_id, kst_date)별로 실행, 기준값을 보고서에 기록  |
| 2            | Silver `clean_image_inspection`에서 같은 (user_id, kst_date)별로 O01~O06 집계                           |
| 3            | 두 값이 모든 지표(O01~O06)에서 같아야 통과, 하나라도 다르면 실행 FAILED, 값이 다른 지표를 보고서에 기록 |

- kst_date 계산: SQLite에는 시간대 자료형이 없음 → `date(created_at, '+9 hours')`로 한국 날짜를 구함
- 이유: 한국은 서머타임이 없어 UTC에 9시간을 더하면 항상 한국 시각
- ORM으로 쓸 때는 `TruncDate("created_at", tzinfo=ZoneInfo("Asia/Seoul"))`
- 기준값은 같은 트랜잭션 안에서 집계
- 이유: 배치가 실행되는 동안에도 Job은 PROCESSING에서 SUCCESS로 바뀜, 다른 시점에 집계한 값과 비교하면 파이프라인이 맞아도 숫자가 어긋남

## 6. 품질 보고서 (Quality Report) — `reports/{run_id}.json`

- 담는 내용: 원천별 읽은 수, Bronze 저장 수, Silver 저장 수, dead_letter 수와 사유별 수, 검증 규칙별 결과, 대사 결과, 기준 시각, 소요 시간
