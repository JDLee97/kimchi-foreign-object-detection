# 부록 03. Lakehouse 상세 명세 (Bronze·Silver Specification)

> 원천 문서: [[../03_테이블명세서|03. 테이블명세서]] · [[../02_ERD|02. ERD]]

## 목차 (Table of Contents)

- [[#1. 저장 구조 및 직렬화 규칙 (Storage and Serialization)|1. 저장 구조 및 직렬화 규칙]]
- [[#2. 정제 계층 스키마 및 검증 규칙 (Silver Schema and Validation)|2. 정제 계층 스키마 및 검증 규칙]]
- [[#3. 대사 및 품질 보고서 (Reconciliation and Quality Report)|3. 대사 및 품질 보고서]]

---

## 1. 저장 구조 및 직렬화 규칙 (Storage and Serialization)

```text
warehouse/
├── bronze/{source}/{run_id}/part-000.jsonl       # 원천 행 1개 = 1줄 (envelope 6개 키)
├── silver/{dataset}/{run_id}/part-000.parquet    # clean_image_inspection, clean_detection
├── dead_letter/{run_id}/{source}.jsonl           # 비필수 검증 실패 행 격리
├── reports/{run_id}.json                         # 품질 보고서
└── latest.json                                   # 마지막 성공 run_id (검증·대사 통과 후 교체)
```

| 항목 (Item) | 기준 (Rule) |
| --- | --- |
| 불변성·격리 | `warehouse/`는 `.gitignore` 대상. 실행별 신규 `run_id` 폴더 생성, 직전 성공 폴더 덮어쓰기 금지 |
| Bronze 직렬화 | `DjangoJSONEncoder` 사용: `schema_version`, `source_table`, `source_pk`(UUID 36자), `extracted_at`(UTC ISO), `run_id`, `payload`. JSON 컬럼은 이중 문자열화 없이 값 그대로 저장 |
| 제외 대상 | `app_user`(개인정보 보호), `ai_model.artifact_ref`(서버 내부 경로), 원본 사진 파일(경로 `input_ref`만 기록) |

---

## 2. 정제 계층 스키마 및 검증 규칙 (Silver Schema and Validation)

- **`clean_image_inspection`** *(1행 = 검사 요청 1건)*: `run_id`, `job_id`, `user_id`, `request_id`, `status`, `created_at_utc`, `kst_date`, `finished_at_utc`, `ai_model_id`, `model_version`, `rule_version`, `event_id`, `ai_decision`, `final_decision`, `detection_count`, `error_code`, `retry_of_job_id`
- **`clean_detection`** *(1행 = 검출 이물 1개)*: `run_id`, `event_id`, `job_id`, `detection_index`, `class_id`, `class_label`, `confidence`, `x_min`, `y_min`, `x_max`, `y_max`

| 정제 전 검증 규칙 (Bronze 원천 기준) | 필수 | 실패 시 처리 |
| --- | :---: | --- |
| 키 중복 없음 (`job_id`, `(event_id, detection_index)`) | 예 | 실행 `FAILED` |
| 허용값 준수 (`status`, 판정) 및 참조 무결성 (Event→Job, Detection→Event) | 예 | 실행 `FAILED` |
| `SUCCESS` Job은 Event 1건, `FAILED`·`PROCESSING`은 0건 | 예 | 실행 `FAILED` |
| `detection_count` = Bronze 기준 실제 Detection 줄 수 | 예 | 실행 `FAILED` |
| `final_decision = COALESCE(human_decision, ai_decision)` (`raw_inference`) | 예 | 실행 `FAILED` |
| `bbox` 좌표가 사진 크기 범위 내 | 아니오 | 해당 행 `dead_letter/{run_id}/` 격리 |

---

## 3. 대사 및 품질 보고서 (Reconciliation and Quality Report)

- **대사 절차**: Bronze 추출과 같은 단일 읽기 트랜잭션(SQLite WAL) 안에서 `03` 3.1절 SQL을 `(user_id, kst_date)`별(`date(created_at, '+9 hours')`)로 실행해 기준값을 기록하고, Silver 집계값(`O01`~`O06`)과 전 항목 일치 시에만 통과합니다.
- **품질 보고서 (`reports/{run_id}.json`)**: 원천·Bronze·Silver 건수, `dead_letter` 수 및 사유별 집계, 규칙별 검증 결과, 대사 결과, `cutoff_at`, 소요 시간을 기록합니다.
