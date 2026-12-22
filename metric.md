# 측정 지표 (metric.md)

팀 시트 '측정 지표' 탭의 번호(L01~L13)에 맞춰 우리 프로젝트의 지표를 정리한 표이다. 아직 메트릭으로 재지 않는 지표는 측정 위치를 비워 두었다.

줄 번호 기준: 2026-12-22, `main` 7f91777

| Metric ID | 측정 지표 | 목적 | 측정 위치 | 단위 |
|---|---|---|---|---|
| L01 | 검사 접수 건수 | 검사가 얼마나 많이 접수되는가? | Django `backend/inspections/metrics.py:43` | 건, 건/초 |
| L02 | 큐 등록 기록 | 접수한 작업이 큐에 등록됐는가? | | 건 |
| L03 | Redis 큐 길이 | Redis에 대기 중인 작업이 몇 개인가? | Django `backend/inspections/pipeline_metrics.py:19` (Redis 조회) | 건 |
| L04 | 작업 대기시간 | 작업이 시작되기까지 얼마나 기다렸는가? | Celery `backend/inspections/tasks.py:39` | 초 |
| L05 | Worker↔FastAPI 통신시간 | AI 호출에서 추론 외에 걸린 시간은 얼마인가? | Celery `backend/inspections/services.py:250` (왕복 시간 − L06) | 초 |
| L06 | AI 처리시간 | 실제 AI 추론에 얼마나 걸렸는가? | FastAPI `ai-server/main.py:129` | 초 |
| L07 | 추가 지연시간 | 실험용으로 넣은 지연은 얼마인가? | FastAPI `ai-server/main.py:111`, `:113` | 초 |
| L08 | DB 저장시간 | 결과 저장에 얼마나 걸렸는가? | Celery `backend/inspections/services.py:258` | 초 |
| L09 | 완료 건수 (성공) | 몇 건을 성공했는가? | Celery `backend/inspections/tasks.py:24` | 건, 건/초 |
| L10 | 전체 완료시간 | 작업 생성부터 결과 저장까지 얼마나 걸렸는가? | Celery `backend/inspections/tasks.py:28` | 초 |
| L11 | 완료 건수 (AI 실패) | AI 단계에서 몇 건 실패했는가? | Celery `backend/inspections/tasks.py:26` | 건, 건/초 |
| L12 | 완료 건수 (저장 실패·끊김) | 저장 실패나 중단은 몇 건인가? | Celery `backend/inspections/tasks.py:26` (저장 실패만) | 건 |
| L13 | 프로세스 메모리 사용량 | 오래 실행할 때 메모리가 계속 늘어나는가? | Django·FastAPI `/metrics` (기본 제공 지표) | MB |
