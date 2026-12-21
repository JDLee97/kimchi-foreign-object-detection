"""
[12-5] 부하 실험 스크립트 — 03. 실험시나리오 A~D (+ P: 1초에 1건)

하는 일
  1) 작업자 계정으로 로그인 (POST /api/auth/login/)
  2) AI 서버 실험 조건 설정 (POST :8001/experiment → 지연·오류 확률)
  3) 같은 사진으로 검사 요청을 --count 건, 최대 --concurrency 건씩 동시에 보냄 (API-08)
  4) 모든 Job이 끝날 때까지 조회 (API-09) → 성공·실패·시간 요약 출력
  5) 끝나면 AI 서버 실험 조건을 0으로 되돌림

실행 (프로젝트 루트, backend 가상환경 켠 상태: requests 필요)
  A 정상   python scripts/load_test.py --count 1  --concurrency 1
  B 연속   python scripts/load_test.py --count 30 --concurrency 4
  C 지연   python scripts/load_test.py --count 30 --concurrency 4 --delay-ms 2000
  D 오류   python scripts/load_test.py --count 30 --concurrency 4 --error-rate 0.3
  P 1초 1건 python scripts/load_test.py --count 60 --fps 1

계정·키 (환경변수로 바꿀 수 있음)
  LOAD_USER / LOAD_PASSWORD : 작업자(OPERATOR) 계정. 없으면 실행할 때 물어봄
  AI_SERVICE_KEY            : 없으면 루트 .env 값을 읽음
"""
import argparse
import getpass
import os
import statistics
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]


def read_env_key(name):
    """루트 .env에서 값 하나 읽기 (python-dotenv 없이)"""
    if os.getenv(name):
        return os.getenv(name)
    env = ROOT / '.env'
    if env.exists():
        for line in env.read_text(encoding='utf-8').splitlines():
            if line.startswith(f'{name}='):
                return line.split('=', 1)[1].strip()
    return None


def pick_image(path):
    if path:
        return Path(path)
    found = sorted((ROOT / 'backend' / 'media').rglob('*.jp*g'), key=lambda p: p.stat().st_mtime)
    if not found:
        sys.exit('사진이 없습니다. --image 경로를 지정하세요')
    return found[-1]                                    # 가장 최근에 검사한 사진


def login(base, user, password):
    r = requests.post(f'{base}/api/auth/login/', json={'username': user, 'password': password}, timeout=10)
    if r.status_code != 200:
        sys.exit(f'로그인 실패 {r.status_code}: {r.text[:200]}')
    return r.json()['access']


def set_experiment(ai_base, key, delay_ms, error_rate):
    r = requests.post(f'{ai_base}/experiment', json={'delay_ms': delay_ms, 'error_rate': error_rate},
                      headers={'X-Service-Key': key}, timeout=5)
    if r.status_code != 200:
        sys.exit(f'AI 서버 실험 조건 설정 실패 {r.status_code}: {r.text[:200]}\n'
                 '→ 루트 .env의 EXPERIMENT_MODE=1 (바꾼 뒤 docker compose up -d ai-server), AI_SERVICE_KEY 확인')


def pct(values, p):
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


def fmt(v):
    return '-' if v is None else f'{v:.2f}s'


def main():
    ap = argparse.ArgumentParser(description='조각김치 부하 실험 (12-5)')
    ap.add_argument('--count', type=int, default=1, help='총 요청 수')
    ap.add_argument('--concurrency', type=int, default=1, help='동시에 보내는 요청 수')
    ap.add_argument('--delay-ms', type=int, default=0, help='AI 서버 추가 지연 (실험 C)')
    ap.add_argument('--error-rate', type=float, default=0.0, help='AI 서버 강제 오류 확률 0~1 (실험 D)')
    ap.add_argument('--fps', type=float, default=0, help='초당 요청 수로 일정하게 보냄 (실험 P). 0이면 사용 안 함')
    ap.add_argument('--wait-seconds', type=int, default=300, help='결과를 기다리는 최대 시간')
    ap.add_argument('--image', help='보낼 사진. 없으면 backend/media에서 가장 최근 사진')
    ap.add_argument('--base', default='http://127.0.0.1:8000')
    ap.add_argument('--ai-base', default='http://127.0.0.1:8001')
    a = ap.parse_args()

    user = os.getenv('LOAD_USER') or input('작업자 아이디: ')
    password = os.getenv('LOAD_PASSWORD') or getpass.getpass('비밀번호: ')
    key = read_env_key('AI_SERVICE_KEY') or 'dev-service-key'
    image = pick_image(a.image)
    data = image.read_bytes()

    token = login(a.base, user, password)
    headers = {'Authorization': f'Bearer {token}'}
    run_id = datetime.now().strftime('%H%M%S')
    print(f'[실험 {run_id}] count={a.count} concurrency={a.concurrency} delay_ms={a.delay_ms} '
          f'error_rate={a.error_rate} fps={a.fps} image={image.name}')

    # 실험 C(지연)·D(오류)일 때만 AI 서버 조건을 바꿈 → A·B는 EXPERIMENT_MODE=0이어도 실행됨
    use_exp = a.delay_ms > 0 or a.error_rate > 0
    if use_exp:
        set_experiment(a.ai_base, key, a.delay_ms, a.error_rate)
    try:
        def submit(i):
            rid = f'load-{run_id}-{i:03d}-{uuid.uuid4().hex[:6]}'
            t0 = time.perf_counter()
            r = requests.post(f'{a.base}/api/inspections/', headers=headers,
                              files={'image': (image.name, data)}, data={'request_id': rid}, timeout=30)
            ms = (time.perf_counter() - t0) * 1000
            job_id = r.json().get('job_id') if r.headers.get('content-type', '').startswith('application/json') else None
            return {'i': i, 'http': r.status_code, 'job_id': job_id, 'accept_ms': ms}

        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=max(1, a.concurrency)) as pool:
            futures = []
            for i in range(a.count):
                futures.append(pool.submit(submit, i))
                if a.fps > 0:
                    time.sleep(1 / a.fps)
            sent = [f.result() for f in futures]
        send_sec = time.perf_counter() - start

        # 결과 기다리기 (API-09)
        pending = {s['job_id']: s for s in sent if s['job_id']}
        done = {}
        deadline = time.time() + a.wait_seconds
        while pending and time.time() < deadline:
            for job_id in list(pending):
                r = requests.get(f'{a.base}/api/inspections/{job_id}/', headers=headers, timeout=10)
                if r.status_code == 401:                       # access 토큰 15분 만료 → 다시 로그인
                    headers['Authorization'] = f'Bearer {login(a.base, user, password)}'
                    continue
                body = r.json()
                if body.get('status') != 'PROCESSING':
                    done[job_id] = body
                    pending.pop(job_id)
            if pending:
                time.sleep(0.5)
        total_sec = time.perf_counter() - start
    finally:
        if use_exp:
            set_experiment(a.ai_base, key, 0, 0.0)             # 다음 실험에 영향 없게 되돌림

    # 요약
    http_codes = {}
    for s in sent:
        http_codes[s['http']] = http_codes.get(s['http'], 0) + 1
    status_count, errors, e2e = {}, {}, []
    for body in done.values():
        status_count[body['status']] = status_count.get(body['status'], 0) + 1
        if body.get('error_code'):
            errors[body['error_code']] = errors.get(body['error_code'], 0) + 1
        if body.get('finished_at'):
            c = datetime.fromisoformat(body['created_at'].replace('Z', '+00:00'))
            f = datetime.fromisoformat(body['finished_at'].replace('Z', '+00:00'))
            e2e.append((f - c).total_seconds())
    accept = [s['accept_ms'] / 1000 for s in sent]
    finished = len(done)
    fail = status_count.get('FAILED', 0) + status_count.get('INTERRUPTED', 0)

    print('-' * 60)
    print(f'접수 HTTP        {http_codes}   (202 = 새 접수)')
    print(f'접수 응답시간    평균 {fmt(statistics.mean(accept))}  p95 {fmt(pct(accept, 95))}')
    print(f'최종 상태        {status_count}   미완료 {len(pending)}건')
    print(f'실패 원인        {errors or "-"}')
    print(f'실패율           {fail / finished * 100:.1f}%' if finished else '실패율           -')
    print(f'전체 완료시간(1초 단위) 평균 {fmt(statistics.mean(e2e) if e2e else None)}  '
          f'p95 {fmt(pct(e2e, 95))}  최대 {fmt(max(e2e) if e2e else None)}')
    print(f'보내는 데 걸린 시간 {send_sec:.1f}s / 전부 끝날 때까지 {total_sec:.1f}s')
    print(f'처리량           {finished / total_sec:.2f}건/초' if total_sec else '')
    print('-' * 60)
    print('Grafana(127.0.0.1:3000)에서 이 시간대 그래프를 캡처하고, 위 숫자를 03. 실험시나리오 시트에 기록하세요.')


if __name__ == '__main__':
    main()
