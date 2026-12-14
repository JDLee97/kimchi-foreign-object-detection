# 부록 03. Lakehouse 상세 명세 (Bronze·Silver Specification)

> 원천 문서: [[../03_테이블명세서|03. 테이블명세서]] · [[../02_ERD|02. ERD]]
> 기준: `02` 2절, `03` 2.6절·3.2절 (2026-12-14 최종 ERD). 실행 기록 컬럼은 `pipeline_run`의 `id`, `status`, `cutoff_at`, `started_at`, `duration_ms`, `bronze_path`, `silver_path`, `gold_path`, `row_counts`, `error_message`만 사용합니다.

## 목차 (Table of Contents)

- [[#1. 저장 구조 및 증분 적재 규칙 (Storage and Incremental Load)|1. 저장 구조 및 증분 적재 규칙]]
- [[#2. 정제 계층 스키마 및 검증 규칙 (Silver Schema and Validation)|2. 정제 계층 스키마 및 검증 규칙]]
- [[#3. 대사 및 실행 결과 기록 (Reconciliation and Run Record)|3. 대사 및 실행 결과 기록]]

---

## 1. 저장 구조 및 증분 적재 규칙 (Storage and Incremental Load)

실행할 때마다 새 폴더를 만들지 않고, 아래 **고정 폴더**에 이번 실행분 파일을 추가합니다.

```text
warehouse/
├── bronze/{source}/part-{pipeline_run.id}.jsonl      # raw_inspection, raw_inference, raw_detection, raw_model (원천 행 1개 = 1줄)
├── silver/{dataset}/part-{pipeline_run.id}.parquet   # clean_image_inspection, clean_detection
└── dead_letter/{source}/part-{pipeline_run.id}.jsonl # 비필수 검증 실패 행 격리
```

| 항목 (Item) | 기준 (Rule) |
| --- | --- |
| 적재 구간 | **직전 `SUCCESS` 실행의 `cutoff_at` < `created_at` ≤ 이번 `cutoff_at`** 인 데이터만 추출 (첫 실행은 처음부터). 이미 적재된 데이터는 다시 넣지 않음 |
| `cutoff_at` 설정 | 실행 시각보다 **2분 이상 이전**으로 설정하고, 추출 전 `fail_stale_jobs`를 실행 → 구간 안의 Job은 모두 `SUCCESS`/`FAILED`로 끝나 이후 바뀌지 않음 |
| 파일 이름 | 실행 번호(`pipeline_run.id`)를 파일 이름에 붙여 실행별 파일을 구분. 이번 실행이 추가한 파일 경로를 `pipeline_run.bronze_path`·`silver_path`에 기록 |
| 실패 시 처리 | 이번 실행이 추가한 파일만 삭제하고 `pipeline_run.status=FAILED` + `error_message`·`duration_ms` 기록. 이전 실행 파일은 건드리지 않으며, 다음 실행이 같은 구간을 다시 적재 |
| Bronze 직렬화 | `DjangoJSONEncoder` 사용, 한 줄 = `schema_version`, `source_table`, `source_pk`, `extracted_at`(UTC ISO), `pipeline_run_id`, `payload`. JSON 컬럼은 이중 문자열화 없이 값 그대로 저장 |
| 제외 대상 | `app_user`(개인정보 보호), `device`(장치 인증키 해시 보호, 장치 구분은 `inspection_job.device_id`로 전달), `ai_model.artifact_ref`(서버 내부 경로), 원본 사진 파일(경로 `input_ref`만 기록), 토큰·비밀번호 |
| 버전 관리 | `warehouse/`는 `.gitignore` 대상 |

---

## 2. 정제 계층 스키마 및 검증 규칙 (Silver Schema and Validation)

운영 DB에서 삭제한 값(`final_decision`, `model_version`, `class_label`)은 Silver 정제 단계에서 조인·계산으로 다시 만듭니다 (`02` 2절).

- **`clean_image_inspection`** *(1행 = 검사 요청 1건)*: `pipeline_run_id`, `job_id`, `user_id`, `device_id`, `source_mode`, `request_id`, `status`, `created_at_utc`, `kst_date`, `ai_model_id`, `model_version`(← `ai_model`), `rule_version`, `event_id`, `ai_decision`, `human_decision`, `final_decision`(계산값), `detection_count`, `error_code`, `retry_of_job_id`
- **`clean_detection`** *(1행 = 검출 이물 1개)*: `pipeline_run_id`, `event_id`, `job_id`, `detection_index`, `class_id`, `class_label`(← `ai_model.class_map[class_id]`), `confidence`, `x_min`, `y_min`, `x_max`, `y_max`

| 정제 전 검증 규칙 (이번 구간 Bronze 기준) | 필수 | 실패 시 처리 |
| --- | :---: | --- |
| 키 중복 없음 (`job_id`, `(event_id, detection_index)`) — 이번 구간 안, 이전 적재분과도 중복 없음 | 예 | 실행 `FAILED` |
| 허용값 준수 (`status`, 판정) 및 참조 무결성 (Event→Job, Detection→Event, Event→Model) | 예 | 실행 `FAILED` |
| `SUCCESS` Job은 Event 1건, `FAILED` Job은 0건 (구간 안에 `PROCESSING` 없음) | 예 | 실행 `FAILED` |
| `detection_count` = Bronze 기준 실제 Detection 줄 수 | 예 | 실행 `FAILED` |
| `class_id`가 해당 모델 `class_map`에 존재 | 예 | 실행 `FAILED` |
| `bbox` 좌표가 사진 크기(`image_width`·`image_height`) 범위 내 | 아니오 | 해당 행 `dead_letter/{source}/` 격리 |

- `final_decision`은 `COALESCE(human_decision, ai_decision)`으로 Silver에서 계산합니다 (운영 DB에는 저장하지 않음).

---

## 3. 대사 및 실행 결과 기록 (Reconciliation and Run Record)

- **대사 절차**: Bronze 추출과 같은 단일 읽기 트랜잭션 안에서 `03` 3.1절 SQL을 이번 적재 구간 데이터에 대해 `(user_id, kst_date)`별로 실행해 기준값을 구하고, Silver 집계값(`O01`~`O06`)과 전 항목이 일치할 때만 통과합니다. (현재 SQLite: `date(created_at, '+9 hours')`, PostgreSQL 전환 후 `created_at AT TIME ZONE 'Asia/Seoul'`)
- **실행 결과 기록**: 별도 보고서 파일은 만들지 않고 `pipeline_run`에 기록합니다.

| 기록 내용 | `pipeline_run` 컬럼 |
| --- | --- |
| 원천·Bronze·Silver·dead letter 건수 | `row_counts` (예: `{"inspection_job": 120, "clean_detection": 45, "dead_letter": 0}`) |
| 이번 실행이 추가한 파일 경로 | `bronze_path`, `silver_path` (`gold_path`는 Data Mart 미생성 단계라 `NULL`) |
| 소요 시간 / 종료 시각 | `duration_ms` / `started_at` + `duration_ms` |
| 검증·대사 실패 사유 | `error_message` (`status=FAILED`) |
