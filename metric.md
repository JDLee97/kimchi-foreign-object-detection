# 측정 지표 (metric.md)

수업자료 12-4의 번호(M01~M06)를 그대로 쓰고, 팀이 추가한 지표를 M07~M11로 이어 붙인 표이다. 아직 메트릭으로 재지 않는 지표는 측정 위치를 비워 두었다.

줄 번호 기준: 2026-12-22, `main` 7f91777

| Metric ID | 측정 지표 | 목적 | 측정 위치 | 단위 |
|---|---|---|---|---|
| M01 | 검사 접수 건수·접수율 | 검사가 얼마나 많이 접수되는가? | Django `backend/inspections/metrics.py:43` | 건, 건/초 |
| M02 | 작업 완료 건수·완료율 | 얼마나 처리했으며, 성공과 실패는 몇 건인가? | Celery `backend/inspections/tasks.py:24` (성공), `:26` (실패) | 건, 건/초 |
| M03 | Redis 큐 길이 | Redis에 대기 중인 작업이 몇 개인가? | Django `backend/inspections/pipeline_metrics.py:19` (Redis 조회) | 건 |
| M04 | 작업 대기시간 | 작업이 시작되기까지 얼마나 기다렸는가? | Celery `backend/inspections/tasks.py:39` | 초 |
| M05 | AI 처리시간·추가 지연시간 | 실제 AI 처리와 인위적인 대기에 각각 얼마나 걸렸는가? | FastAPI `ai-server/main.py:129` (AI 처리), `:111`, `:113` (추가 지연) | 초 |
| M06 | 전체 작업 완료시간 | 작업 생성부터 결과 저장까지 얼마나 걸렸는가? | Celery `backend/inspections/tasks.py:28` | 초 |
| M07 | AI 호출 왕복시간 | AI 서버를 호출하고 응답받기까지 얼마나 걸렸는가? (M05 포함) | Celery `backend/inspections/services.py:250` | 초 |
| M08 | DB 저장시간 | 결과 저장에 얼마나 걸렸는가? | Celery `backend/inspections/services.py:258` | 초 |
| M09 | 큐 등록 기록 | 접수한 작업이 큐에 등록됐는가? | | 건 |
| M10 | 저장 실패·끊김 건수 | 저장 실패나 중단은 몇 건인가? | Celery `backend/inspections/tasks.py:26` (저장 실패만) | 건 |
| M11 | 프로세스 메모리 사용량 | 오래 실행할 때 메모리가 계속 늘어나는가? | Django·FastAPI `/metrics` (기본 제공 지표) | MB |
