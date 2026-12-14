# 02. ERD (Entity Relationship Diagram)

## 목차 (Table of Contents)

- [[#1. ERD (Entity Relationship Diagram)|1. ERD]]
  - [[#1.1 엔티티 목록 및 관계 근거 (Entities and Relationships)|1.1 엔티티 목록 및 관계 근거]]
  - [[#1.2 개념 ERD (Conceptual ERD)|1.2 개념 ERD]]
  - [[#1.3 논리 ERD (Logical ERD)|1.3 논리 ERD]]
  - [[#1.4 물리 ERD (Physical ERD — SQLite)|1.4 물리 ERD (SQLite)]]
- [[#2. Lakehouse 관계 설계 (Lakehouse Relationship Design)|2. Lakehouse 관계 설계]]
- [[#3. Data Mart 관계 설계 (Data Mart Relationship Design)|3. Data Mart 관계 설계]]

---

## 1. ERD (Entity Relationship Diagram)

> 관계 기호(Crow's Foot): `||` 정확히 1 · `o|` 0 또는 1 · `o{` 0 이상 여러 개. 컬럼·제약·기본값의 상세 원본은 `03` 테이블명세서입니다.

### 1.1 엔티티 목록 및 관계 근거 (Entities and Relationships)

| 테이블명 (Table) | 엔티티 (Entity) | PK / 주요 FK | 관련 기능 (`01`) | 도출 근거 (Rationale) |
| --- | --- | --- | --- | --- |
| `app_user` | 사용자 | PK `id` / FK `approved_by_id` | `FR-C-01~03`, `FR-A-01~02` | 사람마다 1건, 인증·승인·역할 관리 |
| `ai_model` | AI 모델 | PK `id` | `FR-O-02`, `FR-O-04` | 여러 검사가 공유, 모델·규칙 버전마다 1건 |
| `inspection_job` | 검사 요청 | PK `id` / FK `user_id`, `ai_model_id`, `retry_of_job_id` | `FR-O-01~02`, `05~06` | 사진 1장 접수마다 1건, 처리 중 상태 변경 |
| `inference_event` | 검사 결과 | PK `id` / FK `job_id`(1:1), `ai_model_id` | `FR-O-03~04` | 성공 요청당 최대 1건, 저장 후 불변 |
| `detection_result` | 검출 이물 | PK `id` / FK `event_id` | `FR-O-03` | 결과 1건당 이물 0~N건 가변 저장 |
| `pipeline_run` | 배치 실행 | PK `id` (독립 엔티티) | `FR-D-03~04` | 배치 실행마다 1건, 업무 행과 독립 |

| 관계 (Relationship) | 카디널리티 | 근거 및 보장 장치 (Enforcement) |
| --- | :---: | --- |
| 사용자 → 검사 요청 / 사용자 → 사용자 | `1:0..N` / `0..1:0..N` | 요청자 FK(`PROTECT`) / 승인 관리자 자기 참조 FK(`NULL` 허용) |
| AI 모델 → 검사 요청 / 검사 결과 | `1:0..N` | 접수 시 활성 모델 고정, 결과에 모델·규칙 버전 스냅샷 복사 |
| 검사 요청 → 검사 결과 / 검사 요청 → 검사 요청 | `1:0..1` / `0..1:0..N` | `UNIQUE(job_id)`+저장 트랜잭션(`SUCCESS` 1건, `FAILED` 0건) / 재검사 `retry_of_job_id` |
| 검사 결과 → 검출 이물 | `1:0..N` | FK + `UNIQUE(event_id, detection_index)` |

- **정규화 및 의도적 중복**: 사용자·모델 상세는 FK 참조로 정규화하고, `inference_event`의 `model_version`·`rule_version`·`image_hash`·`input_ref`·`final_decision`은 추론 시점 스냅샷 보존과 집계 성능을 위해 의도적으로 병행 저장(`CHECK final = COALESCE(human, ai)`).

### 1.2 개념 ERD (Conceptual ERD)

```mermaid
erDiagram
    "사용자" ||--o{ "검사 요청" : "요청한다"
    "사용자" |o--o{ "사용자" : "승인한다"
    "AI 모델" ||--o{ "검사 요청" : "접수 때 정해진다"
    "AI 모델" ||--o{ "검사 결과" : "추론에 쓰인다"
    "검사 요청" ||--o| "검사 결과" : "성공하면 하나 생긴다"
    "검사 요청" |o--o{ "검사 요청" : "재검사가 원래 요청을 가리킨다"
    "검사 결과" ||--o{ "검출 이물" : "0개 이상 담는다"
```

### 1.3 논리 ERD (Logical ERD)

```mermaid
erDiagram
    app_user ||--o{ inspection_job : "user_id"
    app_user |o--o{ app_user : "approved_by_id"
    ai_model ||--o{ inspection_job : "ai_model_id"
    ai_model ||--o{ inference_event : "ai_model_id"
    inspection_job ||--o| inference_event : "job_id"
    inspection_job |o--o{ inspection_job : "retry_of_job_id"
    inference_event ||--o{ detection_result : "event_id"

    app_user {
        int id PK
        string username UK
        string role
        string account_status
        int approved_by_id FK
    }
    ai_model {
        int id PK
        string model_key UK
        string model_version UK
        string rule_version UK
        json model_config
        bool is_active
    }
    inspection_job {
        uuid id PK
        string request_id UK
        int user_id FK
        string input_ref
        string image_hash
        string status
        uuid retry_of_job_id FK
        int ai_model_id FK
    }
    inference_event {
        uuid id PK
        uuid job_id FK
        string image_hash
        string ai_decision
        string final_decision
        int detection_count
    }
    detection_result {
        int id PK
        uuid event_id FK
        int detection_index UK
        int class_id
        float confidence
        json bbox
    }
    pipeline_run {
        int id PK
        uuid run_id UK
        string status
        datetime cutoff_at
        json checkpoint
    }
```

### 1.4 물리 ERD (Physical ERD — SQLite)

> 표기: `자료형 컬럼명 키 "길이; NULL 여부; FK 대상"` (`VARCHAR` 길이는 Django 검증, `TEXT JSON`은 `JSON_VALID` CHECK, `CHAR(32)`는 하이픈 제외 UUID, `DATETIME`은 UTC 문자열).

```mermaid
erDiagram
    app_user ||--o{ inspection_job : "user_id"
    app_user |o--o{ app_user : "approved_by_id"
    ai_model ||--o{ inspection_job : "ai_model_id"
    ai_model ||--o{ inference_event : "ai_model_id"
    inspection_job ||--o| inference_event : "job_id"
    inspection_job |o--o{ inspection_job : "retry_of_job_id"
    inference_event ||--o{ detection_result : "event_id"

    app_user {
        INTEGER id PK "NOT NULL"
        VARCHAR username UK "150; NOT NULL"
        VARCHAR name "50; NOT NULL"
        VARCHAR phone "20; NULL"
        VARCHAR email "254; NULL"
        VARCHAR password "128; NOT NULL"
        VARCHAR role "20; NULL"
        VARCHAR account_status "10; NOT NULL"
        BOOL is_active "NOT NULL"
        DATETIME created_at "NOT NULL"
        BIGINT approved_by_id FK "NULL; → app_user.id"
        DATETIME approved_at "NULL"
        DATETIME deactivated_at "NULL"
    }
    ai_model {
        INTEGER id PK "NOT NULL"
        VARCHAR model_key UK "100; NOT NULL"
        VARCHAR model_version UK "50; NOT NULL"
        VARCHAR artifact_ref "255; NOT NULL"
        TEXT class_map "JSON; NOT NULL"
        VARCHAR rule_version UK "50; NOT NULL"
        TEXT model_config "JSON; NOT NULL"
        DATETIME created_at "NOT NULL"
        DATETIME applied_at "NULL"
        TEXT training_info "JSON; NULL"
        BOOL is_active "NOT NULL"
    }
    inspection_job {
        CHAR id PK "32; NOT NULL"
        VARCHAR request_id UK "64; NOT NULL"
        BIGINT user_id FK "NOT NULL; → app_user.id"
        VARCHAR task "20; NOT NULL"
        VARCHAR source_mode "10; NOT NULL"
        TEXT input_ref "NOT NULL"
        VARCHAR image_hash "64; NOT NULL"
        VARCHAR status "12; NOT NULL"
        DATETIME created_at "NOT NULL"
        DATETIME started_at "NULL"
        DATETIME finished_at "NULL"
        TEXT durations_ms "JSON; NULL"
        VARCHAR error_code "50; NULL"
        TEXT error_message "NULL"
        CHAR retry_of_job_id FK "32; NULL; → inspection_job.id"
        BIGINT ai_model_id FK "NOT NULL; → ai_model.id"
    }
    inference_event {
        CHAR id PK "32; NOT NULL"
        CHAR job_id FK, UK "32; NOT NULL; → inspection_job.id"
        VARCHAR image_hash "64; NOT NULL"
        REAL inference_ms "NOT NULL"
        VARCHAR task "20; NOT NULL"
        VARCHAR source_mode "10; NOT NULL"
        TEXT input_ref "NOT NULL"
        VARCHAR result_ref "255; NULL"
        BIGINT ai_model_id FK "NOT NULL; → ai_model.id"
        VARCHAR model_version "50; NOT NULL"
        VARCHAR rule_version "50; NOT NULL"
        VARCHAR predicted_label "100; NULL"
        VARCHAR expected_label "100; NULL"
        REAL confidence "NULL"
        VARCHAR ai_decision "8; NOT NULL"
        TEXT reasons "JSON; NOT NULL"
        TEXT details "JSON; NULL"
        INTEGER detection_count "NOT NULL"
        INTEGER image_width "NOT NULL"
        INTEGER image_height "NOT NULL"
        DATETIME occurred_at "NOT NULL"
        DATETIME recorded_at "NOT NULL"
        VARCHAR human_decision "8; NULL"
        VARCHAR final_decision "8; NOT NULL"
    }
    detection_result {
        INTEGER id PK "NOT NULL"
        CHAR event_id FK "32; NOT NULL; → inference_event.id"
        INTEGER detection_index UK "NOT NULL"
        INTEGER class_id "NOT NULL"
        VARCHAR class_label "50; NOT NULL"
        REAL confidence "NOT NULL"
        TEXT bbox "JSON; NOT NULL"
    }
    pipeline_run {
        INTEGER id PK "NOT NULL"
        CHAR run_id UK "32; NOT NULL"
        VARCHAR status "12; NOT NULL"
        DATETIME cutoff_at "NOT NULL"
        TEXT checkpoint "JSON; NOT NULL"
        DATETIME started_at "NOT NULL"
        DATETIME ended_at "NULL"
        VARCHAR error_code "64; NULL"
        TEXT report_path "NULL"
    }
```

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
    subgraph BR["Bronze (JSONL, 원천 1행 = 1줄)"]
        RJ[raw_inspection]
        RE[raw_inference]
        RD[raw_detection]
        RM[raw_model]
    end
    subgraph SV["Silver (Parquet)"]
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
    B[배치 run_lakehouse] -. 실행 기록 .-> R
```

| 관계 항목 (Link) | 설계 기준 (Detail) | 참조 |
| --- | --- | --- |
| 원천·개인정보 분리 | `app_user`를 제외한 업무 테이블 4개만 읽기 전용 추출 (`app_user` 미추출) | `03` 1.4절 |
| 원천 역추적 | Bronze 각 줄에 `source_table`, `source_pk`, `run_id`를 기록해 DB 행과 논리 연결 | `부록/03_Lakehouse상세명세` |
| 실행 단위 격리 | `warehouse/` 내 `run_id` 폴더별 저장, `pipeline_run.run_id` 값으로 연결(물리 FK 없음) | `03` 2.6절 |

---

## 3. Data Mart 관계 설계 (Data Mart Relationship Design)

- **현재 미포함 결정**: 초기 운영 단계에서는 별도 Data Mart(Gold 집계 테이블)를 생성하지 않습니다.
- **근거**: 현재 통계 기능은 작업자 본인 당일 현황(`O01`~`O06`) 1종뿐이며, `inspection_job(user_id, created_at)` 인덱스 기반 운영 DB 직접 집계로 성능이 충분합니다. 향후 전체 기간·모델별·작업자별 관리자 통계 확장 시 Silver(`clean_image_inspection`)를 원천으로 Gold/Data Mart를 추가 연결합니다.
