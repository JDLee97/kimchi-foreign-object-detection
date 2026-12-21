"""
[12-5] AI 서버 측정 지표 (03. 실험시나리오 '측정 지표' L06·L07)
  ai_delay     L07 실험용으로 일부러 넣은 지연 시간 (없으면 0)
  ai_pipeline  L06 실제 YOLO 추론 시간
"""
from prometheus_client import Counter, Histogram

# 이름을 Django 쪽(kimchi_stage_duration_seconds)과 다르게: Django 테스트가 두 파일을 한 프로세스에서 불러옴
STAGE = Histogram(
    'kimchi_ai_stage_duration_seconds', 'AI 서버 구간별 시간',
    ['stage'],
    buckets=(.005, .01, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60))

# 실험 D: 일부러 낸 오류 수 (실제 오류와 구분)
FORCED_ERRORS = Counter('kimchi_ai_forced_errors_total', '실험용 강제 오류 수')

for _stage in ('ai_delay', 'ai_pipeline'):
    STAGE.labels(_stage)
