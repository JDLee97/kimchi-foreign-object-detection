// S04 실시간 검사 (05 2.6절·3.5절, API-16~21)
const $ = id => document.getElementById(id);
const FRAME_MS = Number($('live-video').dataset.interval) * 1000;   // 프레임 전송 간격 (settings)
const POLL_MS = 1000, WAIT_MAX_MS = 30000;   // 1초마다 결과 조회, 결과는 최대 30초 기다림
let session = null, stream = null, timers = [];
let sent = null;          // 마지막으로 보낸 프레임 {id, at, width, height}
let shownId = null, clockGap = 0, lost = false, polling = false, sending = false;

function msg(t, err) { $('live-message').textContent = t || ''; $('live-message').className = 'msg' + (err ? ' err' : ''); }
function lamp(id, on) { $(id).className = 'lamp' + (on === null ? '' : on ? ' on' : ' off'); }
function chips(v) { ['camera', 'video', 'ai', 'save', 'server'].forEach(k => { if (k in v) lamp('chip-' + k, v[k]); }); }
function banner(cls, t) { $('live-banner').className = 'live-banner ' + cls; $('banner-text').textContent = t; }
const running = () => session && session.status === 'RUNNING';

function cameraState(on) {     // true 정상 / false 끊김 / null 연결 전
  lamp('camera-lamp', on); chips({ camera: on, video: on });
  $('camera-text').className = 'lamp-text' + (on === null ? '' : on ? ' on' : ' off');
  $('camera-text').textContent = on === null ? '연결 전' : on ? '정상 작동' : '연결 끊김';
  $('reconnect-btn').classList.toggle('hidden', on !== false || !running());
}
function controls() {
  const on = running();
  $('start-btn').disabled = on || !$('camera-select').value; $('end-btn').disabled = !on; $('camera-select').disabled = on;
  $('session-pill').textContent = on ? '검사 중' : session ? '종료됨' : '대기';
  $('session-pill').className = 'pill ' + (on ? 'run' : session ? 'ng' : '');
}
function clock() {
  if (!session) return;
  const end = session.ended_at ? new Date(session.ended_at) : Date.now() + clockGap;
  const s = Math.max(0, Math.floor((end - new Date(session.started_at)) / 1000));
  $('runtime').textContent = [s / 3600, s / 60 % 60, s % 60].map(v => pad(Math.floor(v))).join(':');
}

// --- 카메라
async function openCamera() {
  if (!navigator.mediaDevices) throw new Error('no camera');       // https 또는 localhost에서만 카메라 사용 가능
  stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 } } });
  $('live-video').srcObject = stream; await $('live-video').play();
  stream.getVideoTracks()[0].addEventListener('ended', cameraLost);
}
function closeCamera() { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; }
async function cameraLost() {
  closeCamera(); cameraState(false); clearBoxes(); $('last-frame').classList.remove('hidden');
  msg('카메라 연결이 끊겼습니다. [재연결]을 누르세요', true);
  if (running()) await apiFetch('/api/live-sessions/' + session.session_id + '/camera-status/', { method: 'PATCH', body: { camera_status: 'DISCONNECTED' } });
}
async function grab() {
  const v = $('live-video'), c = document.createElement('canvas');
  c.width = v.videoWidth; c.height = v.videoHeight;
  if (!c.width) return null;
  c.getContext('2d').drawImage(v, 0, 0);
  return { blob: await new Promise(r => c.toBlob(r, 'image/jpeg', 0.9)), width: c.width, height: c.height };
}

// --- 박스: 영상과 같은 비율(contain)로 그림
function clearBoxes() { const c = $('live-canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height); }
function drawBoxes(detections) {
  const c = $('live-canvas'); c.width = c.clientWidth; c.height = c.clientHeight;
  const s = Math.min(c.width / sent.width, c.height / sent.height);
  paintBoxes(c.getContext('2d'), detections, s, (c.width - sent.width * s) / 2, (c.height - sent.height * s) / 2);
}

// --- 5초마다 프레임 1장 보내기 (API-19)
async function sendFrame() {
  if (!running() || sending || $('chip-camera').className.includes('off')) return;
  const waiting = sent && sent.id !== shownId;
  if (waiting && Date.now() - sent.at < WAIT_MAX_MS) return;       // 앞 프레임 결과를 기다리는 중이면 건너뜀
  if (waiting) { chips({ ai: false }); $('last-frame').classList.remove('hidden'); }
  sending = true;
  try {
    const f = await grab(); if (!f || !running()) return;
    const fd = new FormData(); fd.append('image', f.blob, 'frame.jpg'); fd.append('captured_at', new Date().toISOString());
    const r = await apiFetch('/api/live-sessions/' + session.session_id + '/frames/', { method: 'POST', body: fd });
    if (!r.ok) {
      if (r.status === 0) return connection(false);
      if (r.error_code === 'SESSION_NOT_RUNNING') return poll();
      chips({ ai: false }); return msg(r.message || '프레임을 보내지 못했습니다', true);
    }
    clearBoxes(); sent = { id: r.data.event_id, at: Date.now(), width: f.width, height: f.height };
  } finally { sending = false; }
}

function connection(ok) {
  chips({ server: ok });
  if (!ok) { lost = true; clearBoxes(); $('last-frame').classList.remove('hidden'); banner('LOST', '서버 연결이 끊겼습니다 · 다시 연결되면 이어서 검사합니다'); }
  else if (lost) { lost = false; banner('', '실시간 검사 중'); }
}

// --- 1초마다 결과 조회 (API-18)
async function poll() {
  if (polling) return; polling = true;
  const r = await apiFetch('/api/live-sessions/current/'); polling = false;
  if (!r.ok) return r.status === 0 ? connection(false) : msg(r.message || '결과를 조회하지 못했습니다', true);
  connection(true);
  const wasRunning = running(); session = r.data.session; if (!session) return controls();
  clockGap = new Date(r.data.server_time) - Date.now();
  if (wasRunning && !running()) stopTimers();
  controls(); clock();
  const e = r.data.latest_event;
  if (e && e.event_id !== shownId) {
    shownId = e.event_id; chips({ ai: true, save: e.ai_decision !== 'NG' || !!e.result_ref }); $('last-frame').classList.add('hidden');
    if (sent && sent.id === e.event_id) drawBoxes(e.detections);    // 같은 프레임일 때만 박스 표시
    showResult(e, r.data.latest_ng);
  }
}

function showResult(e, ng) {
  const NAME = { OK: '이물 미검출 (OK)', NG: '이물 검출 (NG)', UNKNOWN: '판정불가 (UNKNOWN)' };
  const at = ng && ng.event_id ? ng : null;          // 마지막 NG는 다음 OK 프레임이 와도 계속 보여줌
  banner(at ? 'NG' : '', at ? '이물 검출 · 검출 시각 ' + kstClock(at.occurred_at) : '실시간 검사 중 · 이물 미검출');
  const show = at || e;
  $('live-result').className = 'result ' + show.ai_decision;
  $('live-decision').textContent = NAME[show.ai_decision];
  $('live-time').textContent = (at ? '검출 시각 ' : '검사 시각 ') + kst(show.occurred_at, false) + ' ' + kstClock(show.occurred_at) +
    (at && e.event_id !== at.event_id ? ' · 최근 프레임 ' + NAME[e.ai_decision] : '');
  $('live-body').classList.remove('hidden');
  $('live-count').textContent = show.detection_count + '건'; $('live-types').innerHTML = typeList(show.detections);
  $('live-info').classList.toggle('hidden', !at);
  if (at) $('live-info').innerHTML = (at.result_ref ? '<b>증빙 사진을 저장했습니다.</b>' : '<b>증빙 사진 저장에 실패했습니다. (판정 결과는 저장됨)</b>') + '검사는 계속됩니다. 끝내려면 [종료]를 누르세요.';
}

function startTimers() { stopTimers(); timers = [setInterval(sendFrame, FRAME_MS), setInterval(poll, POLL_MS), setInterval(clock, 1000)]; sendFrame(); }
function stopTimers() { timers.forEach(clearInterval); timers = []; }
const guide = t => { $('live-guide').textContent = t; $('live-guide').classList.toggle('hidden', !t); };

// --- 시작·종료·재연결
$('start-btn').addEventListener('click', async () => {
  const btn = $('start-btn'); btn.disabled = true; msg('');
  try { await openCamera(); } catch (e) { cameraState(false); controls(); return msg('카메라를 열 수 없습니다. 연결과 브라우저 권한을 확인하세요', true); }
  const r = await apiFetch('/api/live-sessions/', { method: 'POST', body: { device_id: Number($('camera-select').value) } });
  if (!r.ok) { closeCamera(); cameraState(null); controls(); return msg(r.error_code === 'SESSION_RUNNING' ? '이미 진행 중인 검사가 있습니다' : (r.message || '시작하지 못했습니다'), true); }
  session = r.data; sent = null; shownId = null; clockGap = new Date(session.started_at) - Date.now();
  cameraState(true); chips({ ai: null, save: null, server: true }); controls(); clock(); guide(''); clearBoxes();
  banner('', '실시간 검사 중'); $('live-result').className = 'result LOADING'; $('live-decision').textContent = '검사 중…';
  $('live-time').textContent = '첫 결과를 기다리는 중입니다'; $('live-body').classList.add('hidden');
  startTimers();
});
$('end-btn').addEventListener('click', async () => {
  $('end-btn').disabled = true;
  const r = await apiFetch('/api/live-sessions/' + session.session_id + '/end/', { method: 'POST' });
  if (!r.ok && r.error_code !== 'SESSION_ALREADY_ENDED') { $('end-btn').disabled = false; return msg(r.message || '종료하지 못했습니다', true); }
  stopTimers(); closeCamera(); clearBoxes();
  if (r.ok) session = { ...session, ...r.data }; else await poll();
  controls(); clock(); cameraState(null); chips({ ai: null, save: null, server: null });
  banner('', '검사 종료'); guide('다시 검사하려면 [시작]을 누르세요'); msg('검사를 종료했습니다');
});
$('reconnect-btn').addEventListener('click', async () => {
  try { await openCamera(); } catch (e) { return msg('카메라를 열 수 없습니다. 연결을 확인하세요', true); }
  const r = await apiFetch('/api/live-sessions/' + session.session_id + '/camera-status/', { method: 'PATCH', body: { camera_status: 'CONNECTED' } });
  if (!r.ok) return msg(r.message || '재연결하지 못했습니다', true);
  cameraState(true); $('last-frame').classList.add('hidden'); msg('다시 연결했습니다'); startTimers();
});
$('camera-select').addEventListener('change', controls);

(async () => {
  if (!await bootAuth(['OPERATOR'])) return;
  if (!apiReady('live')) return;
  controls();
  const d = await apiFetch('/api/devices/');
  if (!d.ok) return msg('카메라 목록을 불러오지 못했습니다', true);
  $('camera-select').innerHTML = d.data.results.map(x => `<option value="${x.id}" ${x.config_status === 'READY' ? '' : 'disabled'}>${esc(x.display_ref)}${x.config_status === 'READY' ? '' : ' (설정 전)'}</option>`).join('');
  await poll();                                       // 새로고침해도 진행 중인 세션 복원
  if (running()) {
    $('camera-select').value = session.device_id;
    try { await openCamera(); cameraState(true); guide(''); startTimers(); }
    catch (e) { cameraState(false); msg('진행 중인 검사가 있습니다. [재연결]을 누르세요', true); timers = [setInterval(poll, POLL_MS), setInterval(clock, 1000)]; }
  } else if (session) banner('', '검사 종료');
  controls();
})();
