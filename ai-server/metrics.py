"""
[12-5] AI 서버 측정 지표 (03. 실험시나리오 '측정 지표' L06)
  ai_pipeline  실제 YOLO 추론 시간
  (L07 실험용 지연 ai_delay는 실험 단계에서 지연 옵션과 함께 추가)
"""
from prometheus_client import Histogram

# 이름을 Django 쪽(kimchi_stage_duration_seconds)과 다르게: Django 테스트가 두 파일을 한 프로세스에서 불러옴
STAGE = Histogram(
    'kimchi_ai_stage_duration_seconds', 'AI 서버 구간별 시간',
    ['stage'],
    buckets=(.005, .01, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60))

STAGE.labels('ai_pipeline')
