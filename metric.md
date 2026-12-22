# 측정 지표 (metric.md)

12-4 "측정 지표 및 측정 위치 설계" 양식에 맞춰 우리 프로젝트의 지표를 정리한 표이다.

줄 번호 기준: 2026-12-22, 브랜치 `feat/inspection-stage-log`

| Metric ID | 측정 지표 | 목적 | 측정 위치 | 단위 |
|---|---|---|---|---|
| M01 | 검사 접수 건수·접수율 | 검사가 얼마나 많이 접수되는가? | Django `backend/inspections/metrics.py:43` | 건, 건/초 |
| M02 | 작업 완료 건수·완료율 | 얼마나 처리했으며, 성공과 실패는 몇 건인가? | Celery `backend/inspections/tasks.py:24` (성공), `:26` (실패) | 건, 건/초 |
| M03 | Redis 큐 길이 | Redis에 대기 중인 작업이 몇 개인가? | Django `backend/inspections/pipeline_metrics.py:19` (Redis 조회) | 건 |
| M04 | 작업 대기시간 | 작업이 시작되기까지 얼마나 기다렸는가? | Celery `backend/inspections/tasks.py:39` | 초 |
| M05 | AI 처리시간·추가 지연시간 | 실제 AI 처리와 인위적인 대기에 각각 얼마나 걸렸는가? | FastAPI `ai-server/main.py:129` (AI 처리), `:111`, `:113` (추가 지연) | 초 |
| M06 | 전체 작업 완료시간 | 작업 생성부터 결과 저장까지 얼마나 걸렸는가? | Celery `backend/inspections/tasks.py:28` | 초 |
