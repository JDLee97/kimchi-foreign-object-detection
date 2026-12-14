# 부록 07. AI 서빙 및 Mock 운영 규약 (AI Serving and Mock Conventions)

> 원천 문서: [[../07_공통개발규약|07. 공통개발규약]]

## 목차 (Table of Contents)

- [[#1. FastAPI AI 서빙 운영 규약 (FastAPI Serving Rules)|1. FastAPI AI 서빙 운영 규약]]
- [[#2. Mock 서버 운영 및 시나리오 기준 (Mock Server Scenarios)|2. Mock 서버 운영 및 시나리오 기준]]

---

## 1. FastAPI AI 서빙 운영 규약 (FastAPI Serving Rules)

| 항목 (Item) | 규칙 (Rule) |
| --- | --- |
| 역할·접근 분리 | FastAPI는 추론만 전담(인증·판정·DB 저장은 Django). 브라우저 직접 호출 불가, `127.0.0.1` 바인딩 + `X-Service-Key` 검증 |
| 모델 적재·보호 | 모델은 서버 기동 시 1회 적재 후 재사용. 검증된 모델 가중치·클래스 ID·추론 설정(`imgsz`, `conf`, `iou`) 임의 변경 금지 (`Q14`) |
| 입력·오류 처리 | 업로드 이미지는 Pillow로 내용 검증(사용자 입력 경로 미사용). Django 호출 `timeout` 30초, 추론 실패를 `OK`·`NG`나 Mock으로 대체 금지 |
| 환경 분리 | Django와 FastAPI는 별도 가상환경으로 분리, `ai-server/requirements.txt` 버전 고정. `AI_SERVER_URL`·`AI_SERVICE_KEY`는 환경 변수 주입(저장소 미커밋) |

---

## 2. Mock 서버 운영 및 시나리오 기준 (Mock Server Scenarios)

- AI 서버 연동 전 플랫폼 단독 검증을 위해 `ai-server/mock_main.py`를 사용하며, 실제 서버와 동일한 `/predict`·`/health` 스키마를 유지합니다.
- 실행 시 환경 변수 `MOCK_SCENARIO`로 응답 시나리오를 선택합니다.

| `MOCK_SCENARIO` | 동작 내용 (Behavior) | 연계 검증 (`06`) |
| --- | --- | :---: |
| `ok` | 검출 0건 반환 (`OK` 판정) | `V13` |
| `ng` | `ng_classes` 고신뢰도(0.8) 검출 반환 (`NG` 판정) | `V14` |
| `unknown` | `ng_classes` 저신뢰도(0.3) 검출 반환 (`UNKNOWN` 판정) | `V14` |
| `invalid` | 범위 밖 `bbox` 또는 없는 `class_id` 반환 (`503 AI_RESPONSE_INVALID`) | `V19` |
| `slow` | `timeout`(30초) 초과 지연 (`504 AI_TIMEOUT`) | `V26` |
