# 02. ERD 개요 (ERD Overview)

## 0. 문서의 쓰임 (Purpose)

- ERD(Entity Relationship Diagram, 개체-관계 그림): "무엇을 저장하고 서로 어떻게 이어지는가"를 그린 그림
- `models.py` 작성의 기준
- 이 문서: 세 단계 ERD 안내와 ERD 밖 데이터(Lakehouse) 구조
- ERD 그림: 하위 문서(02_01~02_03)

## 1. 세 단계와 문서 (Three Levels and Documents)

- ERD는 한 번에 완성하지 않고 세 단계로 구체화
- 단계마다 정의 범위가 다름

```text
03_01 데이터 기준 ──▶ 02_01 개념 ERD ──▶ 02_02 논리 ERD ──▶ 02_03 물리 ERD ──▶ 03 테이블명세서
 (저장 기준)           (엔티티 정의)       (관계·키 정의)          (SQLite 구조)       (세부 규칙의 원본)
```

| 단계 (Step) | 문서 (Document) | 정의 범위 (Scope) | 주요 내용 (Main Content)                    |
| ----------- | --------------- | ----------------- | ------------------------------------------- |
| 개념        | 02_01           | 엔티티 정의       | 엔티티 이름, 엔티티 간 연결 여부            |
| 논리        | 02_02           | 관계·키 정의      | 카디널리티와 근거, PK·FK, 핵심 컬럼, 정규화 |
| 물리        | 02_03           | SQLite 물리 구조  | 모든 컬럼, SQLite 자료형, NULL 여부         |

- P0 물리 설계: SQLite 기준

## 2. 관계 기호 읽는 법 (Reading Cardinality Notation)

- 선 양 끝 기호: 상대편 행의 최소·최대 개수를 표시 (까마귀발 표기법, crow's foot)

| 기호 (Symbol) | 뜻 (Meaning)   | 예시 (Example)                         |
| ------------- | -------------- | -------------------------------------- |
| `\|\|`        | 정확히 1       | 검사 요청 하나에는 요청자가 정확히 1명 |
| `o\|`         | 0 또는 1       | 검사 요청 하나에 결과는 없거나 1건     |
| `o{`          | 0 이상 여러 개 | 결과 하나에 이물이 0개 이상            |

## 3. P0 테이블 (P0 Tables)

| 테이블 (Table)   | 요약 (Summary)                     | 관련 기능 (Related Features) |
| ---------------- | ---------------------------------- | ---------------------------- |
| app_user         | 사용자 계정, 승인 상태, 역할       | FR-C-01~03, FR-A-01~02       |
| ai_model         | 검사에 쓴 모델·판정 규칙 버전      | FR-O-02, FR-O-04             |
| inspection_job   | 사진 한 장의 검사 요청과 진행 상태 | FR-O-01~02, 05~06            |
| inference_event  | 검사 결과 한 건(판정)              | FR-O-03~04                   |
| detection_result | 판정 결과 안의 개별 이물 1건       | FR-O-03                      |
| pipeline_run     | Lakehouse 배치 실행 기록           | FR-D-03~04                   |


## 4. Lakehouse 데이터 구조 (Lakehouse Data Structure)

- Lakehouse의 Bronze·Silver: DB 테이블이 아니라 `warehouse/` 폴더의 파일
- 그래서 ERD 그림에는 넣지 않고, **어느 테이블이 어느 파일로 가는지**를 따로 그림
- 파일 형식·검증 규칙·대사: 03_03 Lakehouse명세서
- 배치 실행 기록 테이블: 03 테이블명세서 6절

```mermaid
flowchart LR
    subgraph DB["운영 DB (ERD의 테이블)"]
        J[inspection_job]
        E[inference_event]
        D[detection_result]
        M[ai_model]
        R[pipeline_run]
    end
    subgraph BR["Bronze (JSONL, 원천 행 1개 = 1줄)"]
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

| ERD 연결 (Link to ERD) | 내용 (Detail)                                                                                                 | 참조 문서 (Reference)    |
| ---------------------- | ------------------------------------------------------------------------------------------------------------- | ------------------------ |
| 원천 테이블            | app_user를 뺀 업무 테이블 4개를 읽기만 함, app_user는 개인정보가 있어 추출 안 함                              | 03_03 1·3절, 03_01 8.5절 |
| 원천 추적              | Bronze 한 줄에 원천 테이블 이름과 PK(`source_table`, `source_pk`)를 함께 기록, 파일에서 DB 행으로 역추적 가능 | 03_03 3절                |
| 실행 단위              | 모든 파일은 `run_id` 폴더에 저장, `run_id` = `pipeline_run`의 실행 ID (FK가 아니라 값으로 연결)               | 02_02 3절, 03_03 2절     |
| 저장 단위              | Silver 한 행의 뜻: 실행 1번 기준 검사 요청 1건, 이물 1개                                                      | 03_01 2절                |


