# 02. ERD (Entity Relationship Diagram)

## 목차 (Table of Contents)

- [[#1. ERD (Entity Relationship Diagram)|1. ERD]]
  - [[#1.1 엔티티 목록 및 관계 근거 (Entities and Relationships)|1.1 엔티티 목록 및 관계 근거]]
  - [[#1.2 개념 ERD (Conceptual ERD)|1.2 개념 ERD]]
  - [[#1.3 논리 ERD (Logical ERD)|1.3 논리 ERD]]
  - [[#1.4 물리 ERD (Physical ERD)|1.4 물리 ERD]]
- [[#2. Lakehouse 관계 설계 (Lakehouse Relationship Design)|2. Lakehouse 관계 설계]]
- [[#3. Data Mart 관계 설계 (Data Mart Relationship Design)|3. Data Mart 관계 설계]]

---

## 1. ERD (Entity Relationship Diagram)

> 기준: 최종 Lucidchart ERD "김치 이물검출 ERD" (2026-12-14, `images/erd/kimchi_erd.png`, `images/erd/kimchi_erd_lucidchart.csv`).
> 관계 기호(Crow's Foot): `||` 정확히 1 · `o|` 0 또는 1 · `o{` 0 이상 · `|{` 1 이상. 컬럼·제약·기본값의 상세 원본은 `03` 테이블명세서입니다.

### 1.1 엔티티 목록 및 관계 근거 (Entities and Relationships)

| 테이블명 (Table)       | 엔티티 (Entity)            | PK / 주요 FK / UK                                                                       | 관련 기능 (`01`)               | 도출 근거 (Rationale)           |
| ------------------ | ----------------------- | ------------------------------------------------------------------------------------- | -------------------------- | --------------------------- |
| `app_user`         | 사용자 (회원 정보)             | PK `id` / UK `username`                                                               | `FR-C-01~03`, `FR-A-01~02` | 사람마다 1건, 인증·역할·계정 상태 관리     |
| `ai_model`         | AI 모델                   | PK `id` / UK `(model_key, model_version, rule_version)`                               | `FR-O-02`, `FR-O-04`       | 여러 검사가 공유, 모델·판정 규칙 버전마다 1건 |
| `device`           | 장치 (촬영 카메라)              | PK `id` / UK `device_code`                                                            | `FR-O-01`                  | 사진을 보내는 장치마다 1건, 켜기/끄기·인증 관리 |
| `inspection_job`   | 검사 요청 (요청과 진행 상태)       | PK `id` / FK `user_id`, `device_id`, `ai_model_id`, `retry_of_job_id` / UK `(user_id, request_id)` | `FR-O-01~02`, `05~06`      | 사진 1장 접수마다 1건, 처리 중 상태 변경   |
| `inference_event`  | 검사 결과 (AI 모델 추론)        | PK `id` / FK·UK `job_id`(1:1), FK `ai_model_id`                                       | `FR-O-03~04`               | 성공 요청당 최대 1건, 저장 후 불변       |
| `detection_result` | 검출 이물 (이물 결과)           | PK `id` / FK `event_id` / UK `(event_id, detection_index)`                            | `FR-O-03`                  | 결과 1건당 이물 0~N건 가변 저장        |
| `pipeline_run`     | 배치 실행 (Lakehouse 실행 이력) | PK `id` (독립 엔티티)                                                                      | `FR-D-03~04`               | 배치 실행마다 1건, 업무 행과 FK 없이 독립  |

| 관계 (Relationship) | 카디널리티 (ERD 표기) | 근거 및 보장 장치 (Enforcement) |
| --- | :---: | --- |
| 사용자 → 검사 요청 | `1 : 0..N` | 작업자 1명이 여러 번 검사 요청. 요청자 FK `user_id` (`PROTECT`) |
| 장치 → 검사 요청 | `1 : 1..N` | 사진을 보낸 장치 기록. FK `device_id` `NOT NULL` (`PROTECT`). 웹 업로드는 기본 장치 `web-upload`로 기록 |
| AI 모델 → 검사 요청 | `1 : 1..N` | 접수 시 활성 모델 1개를 고정. FK `ai_model_id` `NOT NULL` (`PROTECT`) |
| AI 모델 → 검사 결과 | `1 : 1..N` | 결과에 실제 추론한 모델 기록. FK `ai_model_id` `NOT NULL` (`PROTECT`) |
| 검사 요청 → 검사 결과 | `1 : 0..1` | `SUCCESS`면 1건, `FAILED`·`PROCESSING`이면 0건. `UNIQUE(job_id)` + 저장 트랜잭션 |
| 검사 요청 → 검사 요청 (재검사) | `0..1 : 0..N` | 재검사는 새 요청이 원래 `FAILED` 요청을 가리킴. 자기 참조 FK `retry_of_job_id` (`NULL` 허용) |
| 검사 결과 → 검출 이물 | `1 : 0..N` | 결과 1건당 이물 0개 이상. FK `event_id` + `UNIQUE(event_id, detection_index)` |

- **AI 모델·장치 쪽 `1..N` 표기**: ERD는 운영 중인 모델·장치가 최소 1건의 요청·결과에 쓰인다는 의미로 `1..N`을 표기했습니다. 단, 새로 등록한 직후의 모델·장치는 0건일 수 있으므로 DB 제약으로 강제하지 않습니다 (DB 수준에서는 `0..N`).
- **정규화 원칙 (최종 ERD 반영)**: 다른 테이블에서 얻을 수 있는 값은 복사 저장하지 않고 FK 조인으로 얻습니다.

| 얻는 값                  | 저장 위치 (원본)                                              | 조회 방법                                               |
| --------------------- | ------------------------------------------------------- | --------------------------------------------------- |
| 사진 경로·해시·검사 방식        | `inspection_job.input_ref`, `image_hash`, `source_mode` | `inference_event.job_id` → `inspection_job`         |
| 모델 버전                 | `ai_model.model_version`                                | `inference_event.ai_model_id` → `ai_model`          |
| 최종 판정                 | (저장 안 함)                                                | 조회 시 계산: `COALESCE(human_decision, ai_decision)`    |
| 이물 이름 (`class_label`) | `ai_model.class_map`                                    | `detection_result.class_id` + 해당 결과의 모델 `class_map` |

- **의도적 중복 (유지)**: `inference_event.rule_version`은 추론 시점의 판정 규칙 버전 스냅샷으로 남깁니다.

### 1.2 개념 ERD (Conceptual ERD)

```mermaid
erDiagram
    "사용자" ||--o{ "검사 요청" : "요청한다"
    "장치" ||--|{ "검사 요청" : "사진을 보낸다"
    "AI 모델" ||--|{ "검사 요청" : "접수 때 정해진다"
    "AI 모델" ||--|{ "검사 결과" : "추론에 쓰인다"
    "검사 요청" ||--o| "검사 결과" : "성공하면 하나 생긴다"
    "검사 요청" |o--o{ "검사 요청" : "재검사가 원래 요청을 가리킨다"
    "검사 결과" ||--o{ "검출 이물" : "0개 이상 담는다"
```

- 흐름: 사용자(웹 업로드) 또는 장치(카메라)가 사진 검사를 요청하고 → 접수 시 정해진 AI 모델이 추론하며 → 성공하면 검사 결과 1건과 검출 이물 0~N건을 저장하고 → 배치 실행이 저장된 결과를 Lakehouse로 추출·정제합니다.
- `배치 실행(pipeline_run)`은 업무 테이블을 읽기만 하고 수정하지 않으므로 관계선이 없는 독립 엔티티입니다 (그림에서 생략).

### 1.3 논리 ERD (Logical ERD)

> 복합 UK는 묶음 이름으로 표시합니다: `UK1(복합)`이 붙은 컬럼들을 묶어 하나의 고유 키가 됩니다 (컬럼 하나만으로는 고유하지 않음).

```mermaid
erDiagram
    app_user ||--o{ inspection_job : "user_id"
    device ||--|{ inspection_job : "device_id"
    ai_model ||--|{ inspection_job : "ai_model_id"
    ai_model ||--|{ inference_event : "ai_model_id"
    inspection_job ||--o| inference_event : "job_id"
    inspection_job |o--o{ inspection_job : "retry_of_job_id"
    inference_event ||--o{ detection_result : "event_id"

    app_user {
        int id PK
        string username UK
        string name
        string role
        string account_status
        bool is_active
        datetime logout_time
    }
    ai_model {
        int id PK
        string model_key UK "UK1(복합)"
        string model_version UK "UK1(복합)"
        string rule_version UK "UK1(복합)"
        json class_map
        json model_config
        bool is_active
    }
    device {
        int id PK
        string device_code UK
        string name
        string device_type
        bool is_active
        string api_key_hash
        datetime created_at
    }
    inspection_job {
        uuid id PK
        int user_id FK "UK1(복합)"
        string request_id UK "UK1(복합)"
        int device_id FK
        string source_mode
        int ai_model_id FK
        uuid retry_of_job_id FK
        string input_ref
        string image_hash
        string status
        datetime created_at
        json durations_ms
        string error_code
    }
    inference_event {
        uuid id PK
        uuid job_id FK, UK
        int ai_model_id FK
        string rule_version
        string predicted_label
        string ai_decision
        string human_decision
        json reasons
        int detection_count
        datetime occurred_at
    }
    detection_result {
        int id PK
        uuid event_id FK "UK1(복합)"
        int detection_index UK "UK1(복합)"
        int class_id
        float confidence
        json bbox
    }
    pipeline_run {
        int id PK
        string status
        datetime cutoff_at
        datetime started_at
        string bronze_path
        string silver_path
        string gold_path
        json row_counts
        int duration_ms
    }
```

| 복합 UK (Composite Unique Key) | 테이블 | 의미 |
| --- | --- | --- |
| `(model_key, model_version, rule_version)` | `ai_model` | 모델·판정 규칙 버전 조합은 1행만 존재 |
| `(user_id, request_id)` | `inspection_job` | 같은 작업자의 같은 요청 재전송은 1건으로 처리 (중복 방지) |
| `(event_id, detection_index)` | `detection_result` | 한 결과 안에서 검출 순번은 고유 |

### 1.4 물리 ERD (Physical ERD)

> **최종 ERD 그림 (Lucidchart)**: 아래 그림이 물리 ERD의 기준입니다. 원본 내보내기는 `images/erd/kimchi_erd_lucidchart.csv`입니다.

![김치 이물검출 물리 ERD](images/erd/kimchi_erd.png)

> 자료형은 PostgreSQL 표기입니다. 현재 구현은 **SQLite**이며, 추후 **PostgreSQL로 전환할 예정**입니다. 컬럼별 상세(길이·NULL·기본값)는 `03` 2절을 참조합니다.

**최종 ERD에서 바뀐 컬럼 (이전 설계 대비)**

| 테이블                | 삭제                                                                                                                             | 추가                                                                                      | 삭제 사유 / 대체 방법                                                                                                                                            |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app_user`         | `approved_by_id`, `approved_at`, `deactivated_at`                                                                              | `logout_time`                                                                           | 관리자는 `ADMIN` 역할로 고정되어 승인자·승인 시각 기록 불필요. 로그아웃 시각을 새로 기록                                                                                                   |
| `ai_model`         | `training_info`                                                                                                                | -                                                                                       | 학습 정보(epoch·성능 등)는 AI 학습 결과물에서 관리                                                                                                                        |
| `inspection_job`   | `task`, `started_at`, `finished_at`                                                                                            | `device_id`                                                                             | 작업 종류는 이물검출 하나뿐. 처리 시간은 `created_at` + `durations_ms`로 확인. 사진을 보낸 장치를 `device_id`로 기록 |
| `device` (새 테이블) | -                                                                                                                              | `id`, `device_code`, `name`, `device_type`, `is_active`, `api_key_hash`, `created_at`   | 사진을 찍어 보내는 카메라 장치 관리 (현재는 카메라 역할만, 장치 내 추론(젯슨)은 확장 검토) |
| `inference_event`  | `confidence`, `model_version`, `image_hash`, `source_mode`, `input_ref`, `final_decision`, `recorded_at`, `task`, `result_ref` | -                                                                                       | Job·모델 테이블과 중복 → FK 조인으로 조회. 최종 판정은 조회 시 계산. 이물별 신뢰도는 `detection_result.confidence` 사용. 결과 이미지는 저장하지 않고 화면에서 원본 이미지 위에 `bbox` 좌표를 덧그림 (`result_ref` 불필요) |
| `detection_result` | `class_label`                                                                                                                  | -                                                                                       | `class_id` + `ai_model.class_map`으로 이름 조회                                                                                                                |
| `pipeline_run`     | `run_id`, `checkpoint`, `ended_at`, `error_code`, `report_path`                                                                | `bronze_path`, `silver_path`, `gold_path`, `row_counts`, `error_message`, `duration_ms` | 실행 식별은 `id`, 적재 위치는 계층별 경로, 처리 건수는 `row_counts`로 기록. 종료 시각은 `started_at` + `duration_ms`로 확인                                                             |

---

## 2. Lakehouse 관계 설계 (Lakehouse Relationship Design)

```mermaid
flowchart LR
    subgraph DB["운영 DB (ERD 테이블)"]
        J[inspection_job]
        E[inference_event]
        D[detection_result]
        M[ai_model]
        R[pipeline_run]
    end
    subgraph BR["Bronze (JSONL, 원천 1행 = 1줄, 고정 폴더에 증분 추가)"]
        RJ[raw_inspection]
        RE[raw_inference]
        RD[raw_detection]
        RM[raw_model]
    end
    subgraph SV["Silver (Parquet, 고정 폴더에 증분 추가)"]
        CI["clean_image_inspection<br/>1행 = 검사 요청 1건"]
        CD["clean_detection<br/>1행 = 이물 1개"]
    end
    J --> RJ
    E --> RE
    D --> RD
    M --> RM
    RJ --> CI
    RE --> CI
    RM --> CI
    RE --> CD
    RD --> CD
    RM --> CD
    B[배치 run_lakehouse] -. "실행 기록 (경로·건수)" .-> R
```

| 관계 항목 (Link)  | 설계 기준 (Detail)                                                                                                                                                                                                                 | 참조                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------- |
| 원천·개인정보 분리    | 업무 테이블 4개(`inspection_job`, `inference_event`, `detection_result`, `ai_model`)만 읽기 전용 추출 (`app_user`·`device` 미추출: 개인정보·장치 인증키 보호). 장치 구분은 `inspection_job.device_id`로 전달                                                                                                                                                                           | `03` 1.4절                        |
| 원천 역추적        | Bronze 각 줄에 `source_table`, `source_pk`, 실행 번호(`pipeline_run.id`)를 기록해 DB 행과 논리 연결                                                                                                                                             | `03` 3.2절, `부록/03_Lakehouse상세명세` |
| 증분 적재 (고정 폴더) | 실행마다 새 폴더를 만들지 않고 `warehouse/bronze/`, `warehouse/silver/` 고정 폴더에 쌓음. 직전 성공 실행의 `cutoff_at` 이후 ~ 이번 `cutoff_at` 이전에 접수된 데이터만 추출해 추가(이미 적재된 데이터는 제외). 이번 실행이 추가한 파일 경로를 `pipeline_run.bronze_path`·`silver_path`에 기록 (물리 FK 없음) | `03` 2.6절, 3.2절                  |
| Silver 파생 컬럼  | 운영 DB에서 삭제한 `final_decision`, `model_version`, `class_label`은 Silver 정제 단계에서 조인·계산으로 다시 만듦                                                                                                                                     | `03` 3.2절                        |

---

## 3. Data Mart 관계 설계 (Data Mart Relationship Design)

- **현재 미포함 결정**: 초기 운영 단계에서는 별도 Data Mart(Gold 집계 테이블)를 생성하지 않습니다. 따라서 `pipeline_run.gold_path`는 `NULL`로 둡니다.
- **근거**: 현재 통계 기능은 작업자 본인 당일 현황(`O01`~`O06`) 1종뿐이며, `inspection_job(user_id, created_at)` 인덱스 기반 운영 DB 직접 집계로 성능이 충분합니다.
- **확장 시 연결**: 전체 기간·모델별·작업자별 관리자 통계가 필요해지면 Silver(`clean_image_inspection`, `clean_detection`)를 원천으로 Gold/Data Mart를 추가하고 결과 위치를 `pipeline_run.gold_path`에 기록합니다.

| 확장 후보 Mart | 1행의 집계 기준 | 원천 (Silver) |
| --- | --- | --- |
| `mart_daily` | 날짜(KST) | `clean_image_inspection` |
| `mart_defect_type` | 날짜 + 이물 클래스 | `clean_detection` |
| `mart_model` | 날짜 + 모델·규칙 버전 | `clean_image_inspection` |
