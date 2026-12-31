// S03 사진 검사 (05 2.5절·3.4절)
const $ = id => document.getElementById(id);
const LABEL = { OK: '이물 미검출 (OK)', NG: '이물 검출 (NG)', UNKNOWN: '판정불가 (UNKNOWN)', FAILED: '검사실패 (FAILED)' };
const REASON = { FOREIGN_OBJECT: '이물 검출', LOW_CONFIDENCE: '신뢰도 낮음', INPUT_INVALID: '입력 사진 부적합' };
const BROWSER_TIMEOUT_MS = 40000;    // 서버 FastAPI timeout(30초)보다 길게 (05 4절)
let currentJob = null;
let lastRequestId = null;
// [비동기] 202(PROCESSING)를 받으면 1초마다 API-09로 결과 조회
const POLL_MS = 1000, POLL_MAX = 90;    // 최대 90초 (서버는 2분 지나면 INTERRUPTED 처리)
let pollTimer = null;

function setMsg(t, err) { $('inspection-message').textContent = t || ''; $('inspection-message').className = 'msg' + (err ? ' err' : ''); }
// key: OK·NG·UNKNOWN·FAILED·LOADING 또는 '' → 결과 칸 전체 색이 바뀜
function setDecision(key, text) { $('result-panel').className = 'result ' + (key || ''); $('result-text').textContent = text; }
function clearResult() {
  clearTimeout(pollTimer); lastResult = null;
  $('result-body').classList.add('hidden'); const c = $('bbox-canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height);
  $('retry-btn').classList.add('hidden'); $('reload-btn').classList.add('hidden'); $('job-status').textContent = '';
}

// --- 사진 선택 (FR-O01)
$('image-input').addEventListener('change', () => {
  clearResult(); setMsg('');
  const f = $('image-input').files[0];
  $('analyze-btn').disabled = !!f;       // 고른 사진이 없으면 카메라 검사라 켜 둠. 잘못된 파일이면 막힘
  $('file-name').textContent = f ? f.name : '선택한 파일 없음';
  if (!f) { showImage(null); setDecision('', '검사 대기'); setMsg('사진을 고르거나, 바로 [AI 검사 실행]을 누르면 카메라로 검사합니다'); return; }
  if (!['image/jpeg', 'image/png'].includes(f.type) || f.size > 10 * 1024 * 1024) {
    showImage(null); setDecision('', '검사 대기'); setMsg('JPEG·PNG, 10MB 이하만 가능합니다', true); return;
  }
  showImage(URL.createObjectURL(f));
  $('analyze-btn').disabled = false;
  setDecision('', '검사 대기'); setMsg('[AI 검사 실행]을 누르세요');
});

function showImage(url) {
  if (url) $('preview-img').src = url; else $('preview-img').removeAttribute('src');
  $('stage-guide').classList.toggle('hidden', !!url);
}

// --- 결과 그리기
async function render(job) {
  currentJob = job;
  sessionStorage.setItem('job_id', job.job_id);
  $('job-status').textContent = '작업 ' + job.job_id.slice(0, 8) + ' · ' + job.status +
    (job.retry_of_job_id ? ' (원래 작업 ' + job.retry_of_job_id.slice(0, 8) + ')' : '');
  $('retry-btn').classList.toggle('hidden', job.status !== 'FAILED');
  $('reload-btn').classList.toggle('hidden', job.status !== 'PROCESSING');
  if (job.status === 'PROCESSING') { setDecision('LOADING', '검사 중…'); setMsg('판정 미확정'); startPolling(job.job_id); return; }
  if (job.status === 'FAILED') {
    setDecision('FAILED', LABEL.FAILED); setMsg(job.message || '검사하지 못했습니다', true);
    $('result-body').classList.add('hidden'); return;
  }
  const r = job.result;
  setDecision(r.ai_decision, LABEL[r.ai_decision]); setMsg('');
  // 사진은 API-15로 (Authorization 헤더가 필요해서 img src에 주소를 바로 못 넣음 → blob으로 받음)
  // [문서-S4-02] 05 4절에 이 방법이 없음
  let imageError = false;
  const res = await fetch(r.image_url, { headers: { Authorization: 'Bearer ' + accessToken } });
  if (res.ok) {
    const img = $('preview-img');
    showImage(URL.createObjectURL(await res.blob()));
    await img.decode().catch(() => {});
    lastResult = r; drawBoxes(r);
  } else imageError = true;
  $('result-body').classList.remove('hidden');
  $('result-count').textContent = r.detection_count + '건';
  $('result-details').innerHTML = typeList(r.detections);
  $('result-scores').textContent = r.detections.length ?
    '신뢰도 ' + r.detections.map(d => '#' + d.detection_index + ' ' + className(d.class_label) + ' ' + d.confidence.toFixed(2)).join(' · ') : '';
  if (r.reasons.length) setMsg('사유: ' + r.reasons.map(x => REASON[x] || x).join(', '));
  if (imageError) setMsg('판정은 끝났지만 사진을 불러오지 못했습니다', true);
}

// [비동기] PROCESSING이 끝날 때까지 1초마다 조회 → SUCCESS/FAILED면 결과 그리기
function startPolling(jobId, n = 0) {
  clearTimeout(pollTimer);
  if (n >= POLL_MAX) { setMsg('처리가 오래 걸립니다. [다시 조회]를 눌러 주세요', true); return; }
  pollTimer = setTimeout(async () => {
    const r = await apiFetch('/api/inspections/' + jobId + '/');
    if (!r.ok) return setMsg('결과를 조회하지 못했습니다', true);
    if (r.data.status === 'PROCESSING') return startPolling(jobId, n + 1);
    render(r.data);
  }, POLL_MS);
}

function drawBoxes(r) {
  // BBox는 원본 px → 표시 크기 비율로 줄여 그림
  const img = $('preview-img'), c = $('bbox-canvas');
  c.width = img.clientWidth; c.height = img.clientHeight;
  paintBoxes(c.getContext('2d'), r.detections, img.clientWidth / r.image_width);
}
let lastResult = null;
window.addEventListener('resize', () => { if (lastResult) drawBoxes(lastResult); });   // 창 크기가 바뀌면 다시 그림

// --- 응답 처리 (05 4절 ⑤ 흐름도)
async function handle(r, resend) {
  if (r.ok) return render(r.data);                                     // 201/200/202 (SUCCESS·FAILED·PROCESSING)
  if (r.status >= 500 && r.job_id) {                                   // Job FAILED (AI 단계 실패)
    const j = await apiFetch('/api/inspections/' + r.job_id + '/');
    return j.ok ? render(j.data) : setMsg(r.message, true);
  }
  if (r.status === 503 && r.error_code) { setDecision('', '검사 서비스 준비 중'); return setMsg(r.message, true); }
  if (r.status === 400) return setMsg('JPEG·PNG, 10MB 이하만 가능합니다', true);
  if (r.status === 409) return setMsg('요청 충돌: ' + (r.message || ''), true);
  if (r.status === 403) return setMsg('권한이 없습니다', true);
  // 네트워크 오류·대기 초과·JSON 아닌 5xx → 같은 request_id로 1회 재전송
  if (resend) return resend();
  setMsg('응답을 받지 못했습니다', true); $('reload-btn').classList.remove('hidden');
}

function postInspection(file, requestId) {
  const fd = new FormData(); fd.append('image', file); fd.append('request_id', requestId);
  const ctl = new AbortController(); const t = setTimeout(() => ctl.abort(), BROWSER_TIMEOUT_MS);
  return apiFetch('/api/inspections/', { method: 'POST', body: fd, signal: ctl.signal }).finally(() => clearTimeout(t));
}

// --- AI 검사 실행 (FR-O02, O03)
$('analyze-btn').addEventListener('click', async () => {
  const f = $('image-input').files[0];
  if (!f) return cameraInspect();       // [16-03] 고른 사진이 없으면 edge16 카메라 사진으로 검사
  const btn = $('analyze-btn');
  busy(btn, true, '검사 중…'); clearResult(); setDecision('LOADING', '검사 중…'); setMsg('판정 미확정');
  lastRequestId = crypto.randomUUID();
  const r = await postInspection(f, lastRequestId);
  await handle(r, async () => handle(await postInspection(f, lastRequestId), null));
  busy(btn, false);
});

// --- [16-03 STEP 6] 카메라로 검사: 촬영 요청 → Windows 프로그램이 촬영·전송 → 검사 결과
const CAMERA_WAIT_MS = 45000;
async function cameraInspect() {
  const btn = $('analyze-btn');
  busy(btn, true, '검사 중…'); clearResult(); showImage(null); setMsg(''); setDecision('LOADING', '카메라 사진을 가져오는 중…');
  await requestCamera();
  busy(btn, false);
}

async function requestCamera() {
  const fail = m => { setDecision('', '검사 대기'); setMsg(m || '카메라 검사를 시작하지 못했습니다', true); };
  const r = await apiFetch('/api/camera/requests/', { method: 'POST' });
  if (!r.ok) return fail(r.message);
  const limit = Date.now() + CAMERA_WAIT_MS;
  while (Date.now() < limit) {
    await new Promise(ok => setTimeout(ok, 500));
    const s = await apiFetch('/api/camera/requests/' + r.data.request_id + '/');
    if (!s.ok) return fail(s.message);
    if (s.data.state === 'FAILED') return fail(s.data.message);
    if (s.data.job_id) {
      const j = await apiFetch('/api/inspections/' + s.data.job_id + '/');
      return j.ok ? render(j.data) : fail(j.message);
    }
  }
  fail('카메라 응답이 늦습니다. 잠시 뒤 다시 눌러 주세요');
}

// --- 재검사 (FR-O05)
$('retry-btn').addEventListener('click', async () => {
  const btn = $('retry-btn'); busy(btn, true);
  const r = await apiFetch('/api/inspections/' + currentJob.job_id + '/retry/', { method: 'POST', body: { request_id: crypto.randomUUID() } });
  busy(btn, false);
  if (r.status === 409) return setMsg('재검사할 수 없는 상태입니다', true);
  await handle(r, null);
});

// --- 다시 조회
$('reload-btn').addEventListener('click', () => loadExisting());

async function loadExisting() {
  const saved = sessionStorage.getItem('job_id');
  if (saved) {
    const r = await apiFetch('/api/inspections/' + saved + '/');
    if (r.ok) return render(r.data);
  }
  const r = await apiFetch('/api/inspections/current/');
  if (r.ok && r.data.job) return render(r.data.job);
}

(async () => { if (await bootAuth(['OPERATOR'])) loadExisting(); })();
