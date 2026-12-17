# 부록 06. DB 검증 샘플 데이터 및 DR 체크리스트 (Verification Evidence, Sample Data, and DR Checklist)

> 원천 문서: [[../06_실행검증및연결도|06. 실행검증및연결도]]

## 목차 (Table of Contents)

- [[#1. 검증 기록 증빙 방법 (How to Record Evidence)|1. 검증 기록 증빙 방법]]
- [[#2. DB·배치 검증용 샘플 데이터 (Sample Data)|2. DB·배치 검증용 샘플 데이터]]
- [[#3. DB 설계 리뷰 체크리스트 (Design Review Checklist)|3. DB 설계 리뷰 체크리스트]]

---

## 1. 검증 기록 증빙 방법 (How to Record Evidence)

| 확인 위치 (Location) | 남길 증빙 (Evidence) |
| --- | --- |
| 브라우저 화면 / F12 Console | 화면 스크린샷(`docs/images/`), 콘솔 오류 0건 캡처 |
| F12 Network | URL, Method, 상태코드, 요청·응답 JSON 캡처 |
| DB / 서버 로그 | 실행 SQL·결과 행 수, 동일 `job_id` 기준 Django·FastAPI 로그 한 줄씩 (비밀번호·토큰 마스킹) |
| FastAPI | Swagger(`/docs`) 추론 응답 및 `/health` 응답 캡처 |

---

## 2. DB·배치 검증용 샘플 데이터 (Sample Data)

- 기준 날짜: `2026-12-07` (KST), 적재 방법: Django shell 또는 fixture

| 테이블 (Table) | 적재 데이터 (Sample Data) |
| --- | --- |
| `app_user` | `admin1`(`ADMIN`, `ACTIVE`, `create_admin`), `worker01`(`OPERATOR`, `ACTIVE`), `worker02`(`OPERATOR`, `ACTIVE`), `newbie`(`PENDING`, `role=NULL`) |
| `ai_model` | `kimchi` / `v1` / `r1`, 활성, `model_config` = `03` 2.2절 기준 |
| `inspection_job` | `worker01` 오늘 10건(`SUCCESS` 8, `FAILED` 1, `PROCESSING` 1 — 1건은 `00:00:00` KST) / 어제 `23:59` KST 1건(`SUCCESS`) / `worker02` 오늘 1건(`FAILED`·`AI_UNAVAILABLE`) |
| `inference_event` | `worker01` 오늘 `SUCCESS` 8건(`OK` 5, `NG` 2, `UNKNOWN` 1) / 어제 `23:59` 1건(`OK`) |
| `detection_result` | `NG` 2건 각 1~2개, `UNKNOWN` 1건 1개(신뢰도 `0.3`), `OK` 0개 |

- `PROCESSING` 1건은 접수 후 2분이 지나면 조회 API에서 `INTERRUPTED`로 정리되므로(`03` 1.2절), `D10`·`D11`·`L04` 완료 전까지 `worker01`로 `S03`·`S06`을 열지 않습니다.

---

## 3. DB 설계 리뷰 체크리스트 (Design Review Checklist)

아래 12개 항목을 팀 전체가 검토 완료하면 `v1.0` 설계 기준선으로 확정합니다 (`00_ID표기규칙및변경이력` 3절).

| 점검 항목 (Item) | 확인 위치 | 확인 |
| --- | --- | :---: |
| 모든 기능에 필요한 데이터가 정의되었는가? | `03` 1.1절, 2절 | [ ] |
| 테이블 1행의 저장 단위(Grain)가 명확한가? | `03` 1.1절 | [ ] |
| AI 예측값과 최종 판정값을 구분했는가? | `03` 2.4절 `ai_decision` / `human_decision`, 최종 판정 = `COALESCE(human_decision, ai_decision)` 계산 | [ ] |
| 작업 실패와 불량 판정을 구분했는가? | `01` 3.1절, `D05` | [ ] |
| PK·FK 및 테이블 관계가 올바른가? | `02` 1절, `D01` | [ ] |
| 중복 데이터 저장을 방지할 수 있는가? | `03` 1.3절, `D02`·`D03`·`D08` | [ ] |
| 필수값과 NULL 허용 기준을 정했는가? | `03` 2.1~2.6절, `02` 1.4절 | [ ] |
| KPI의 계산식과 분모를 정했는가? | `03` 3.1절, `D10` | [ ] |
| Data Mart의 집계 단위를 정했는가? | 현재 해당 없음 (`02` 3절) | - |
| 분석 계층 컬럼의 원본 추적이 가능한가? | Silver→Bronze `source_table`, `source_pk`, `pipeline_run_id` (`부록/03_Lakehouse상세명세`) | [ ] |
| 시간대와 모델·판정 규칙 버전을 정했는가? | `03` 1.4절, 2.2절 `ai_model.model_version`, 2.4절 `rule_version` 스냅샷 | [ ] |
| 샘플 데이터로 ERD와 집계 결과를 검증했는가? | `06` 3.1절 (`D01`~`D14`) | [ ] |
