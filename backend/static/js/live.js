// S04 실시간 검사 (05 2.6절·3.5절)
// - 5초마다 프레임 1장 전송(API-19), 1초마다 결과 조회(API-18). 결과를 기다리는 중이면 이번 프레임은 건너뜀
// - NG가 나와도 검사와 실행 시간은 계속. [종료]를 눌러야 끝남
const $ = id => document.getElementById(id);
const URL_LIVE = '/api/live-sessions/';
const INTERVAL_MS = Number($('live').dataset.interval) * 1000;
const POLL_MS = 1000, WAIT_MAX_MS = 30000;

let session = null;        // 진행 중인 세션 (없으면 null)
let ended = false;         // [종료]로 끝난 세션을 보여 주는 중
let stream = null;         // 브라우저 카메라. 끊기면 null
let pending = null;        // 결과를 기다리는 프레임 {id, sentAt}
let latest = null;         // 마지막 추론 결과
let late = false;          // 결과가 제때 안 옴
let serverLost = false;
let notice = '';           // 시작 실패, 프레임 접수 실패 안내
let startedAt = 0;         // 실행 시간 0초의 브라우저 시각 (서버 시각으로 보정)
let timers = [];
let polling = false;

const kst = iso => new Date(iso).toLocaleString('sv-SE', { timeZone: 'Asia/Seoul' });   // YYYY-MM-DD HH:MM:SS

// ------------------------------------------------------------ 화면 그리기
function show() {
  const running = !!session;
  $('start-btn').disabled = running || !$('camera-select').value;
  $('end-btn').disabled = !running;
  $('camera-select').disabled = running;
  $('camera-box').classList.toggle('locked', running);
  $('reconnect-btn').classList.toggle('hidden', !running || !!stream);

  $('camera-light').className = running ? (stream ? 'on' : 'off') : '';
  $('camera-state').className = $('camera-light').className;
  $('camera-state').textContent = running ? (stream ? '정상 작동' : '연결 끊김') : '대기';
  $('session-state').className = 'pill' + (running ? ' ok' : ended ? ' ng' : '');
  $('session-state').textContent = running ? '검사 중' : ended ? '종료됨' : '대기';

  let text, ng = false;
  if (!running) text = notice || (ended ? '종료됨' : '대기');
  else if (serverLost) text = '서버 연결 끊김 · 다시 연결 중';
  else if (!stream) text = '카메라 연결 끊김';
  else if (notice) text = notice;
  else if (late) text = '마지막 영상';
  else if (latest && latest.ai_decision === 'NG') { ng = true; text = '이물 검출 · 검출 시각 ' + kst(latest.occurred_at).slice(11); }
  else text = '검사 중';
  $('band-text').textContent = text;
  $('live-band').classList.toggle('ng', ng);
  drawBoxes(running && stream && !serverLost && !late && latest ? latest.detections : []);
}

function drawBoxes(detections) {
  // 캔버스를 프레임과 같은 크기로 두고 CSS로 줄여서 겹침 (BBox = 프레임 px)
  const v = $('live-video'), c = $('live-boxes'), ctx = c.getContext('2d');
  c.width = v.videoWidth || 1; c.height = v.videoHeight || 1;
  const px = Math.max(c.width / c.clientWidth, c.height / c.clientHeight);     // 화면 1px = 프레임 px
  ctx.lineWidth = 2 * px; ctx.font = `700 ${13 * px}px sans-serif`; ctx.textAlign = 'center';
  detections.forEach(d => {
    const [x1, y1, x2, y2] = d.bbox;
    ctx.strokeStyle = ctx.fillStyle = typeColor(d.class_label);
    ctx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    ctx.fillText(typeName(d.class_label), (x1 + x2) / 2, y1 > 18 * px ? y1 - 5 * px : y1 + 15 * px);
  });
}

function showNg(e) {
  $('ng-none').classList.toggle('hidden', !!e);
  $('ng-card').classList.toggle('hidden', !e);
  if (!e) return;
  $('ng-time').textContent = kst(e.occurred_at);
  $('ng-count').textContent = e.detection_count + '건';
  $('ng-evidence').textContent = e.result_ref ? '증빙 사진을 저장했습니다.' : '증빙 사진을 저장하지 못했습니다.';
  const counts = {};
  e.detections.forEach(d => counts[d.class_label] = (counts[d.class_label] || 0) + 1);
  $('ng-types').replaceChildren(...Object.entries(counts).map(([label, n]) => {
    const li = document.createElement('li'), name = document.createElement('span'), count = document.createElement('b');
    li.style.setProperty('--type', typeColor(label));
    name.textContent = typeName(label); count.textContent = n + '건';
    li.append(name, count);
    return li;
  }));
}

function showRuntime(sec) {
  const s = Math.max(0, Math.floor(sec)), two = n => String(n).padStart(2, '0');
  $('runtime').textContent = [two(Math.floor(s / 3600)), two(Math.floor(s / 60) % 60), two(s % 60)].join(':');
}
const tickRuntime = () => showRuntime((Date.now() - startedAt) / 1000);

// ------------------------------------------------------------ 카메라
async function openCamera() {
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 1280 } } });
  } catch (e) { stream = null; return false; }
  const mine = stream;
  mine.getVideoTracks()[0].addEventListener('ended', () => {      // 연결이 끊김
    if (stream !== mine) return;
    stream = null; pending = null; show(); saveCameraStatus();
  });
  $('live-video').srcObject = mine;
  await $('live-video').play().catch(() => {});
  return true;
}

function closeCamera() {
  if (stream) stream.getTracks().forEach(t => t.stop());
  stream = null;
  $('live-video').srcObject = null;
}

const cameraStatus = () => stream ? 'CONNECTED' : 'DISCONNECTED';
async function saveCameraStatus() {                               // API-21. 실패하면 poll()이 다시 보냄
  if (!session) return;
  const r = await apiFetch(URL_LIVE + session.session_id + '/camera-status/', {
    method: 'PATCH', body: { camera_status: cameraStatus() } });
  if (r.ok && session) session.camera_status = r.data.camera_status;
}

// ------------------------------------------------------------ 프레임 전송 (5초마다)
async function sendFrame() {
  if (!session || !stream) return;
  if (pending) {
    late = true; show();                                          // 결과가 늦음 → 박스를 지우고 이번 프레임은 건너뜀
    if (Date.now() - pending.sentAt < WAIT_MAX_MS) return;
  }
  const v = $('live-video');
  if (!v.videoWidth) return;
  const frame = pending = { id: null, sentAt: Date.now() };
  const captured_at = new Date().toISOString();
  const c = document.createElement('canvas');
  c.width = v.videoWidth; c.height = v.videoHeight;
  c.getContext('2d').drawImage(v, 0, 0);
  const blob = await new Promise(ok => c.toBlob(ok, 'image/jpeg', 0.9));
  if (!session) return;
  const fd = new FormData();
  fd.append('image', blob, 'frame.jpg'); fd.append('captured_at', captured_at);
  const r = await apiFetch(URL_LIVE + session.session_id + '/frames/', { method: 'POST', body: fd });
  if (r.ok) { frame.id = r.data.event_id; notice = ''; }
  else {
    if (pending === frame) pending = null;                        // 접수 안 됨 → 다음 차례에 다시 보냄
    late = true;
    if (r.status === 0) serverLost = true; else notice = r.message || '프레임을 보내지 못했습니다';
  }
  if (session) show();
}

// ------------------------------------------------------------ 결과 조회 (1초마다)
async function poll() {
  if (polling || !session) return;
  polling = true;
  try {
    const id = session.session_id;
    const r = await apiFetch(URL_LIVE + 'current/');
    if (!session || session.session_id !== id) return;            // 기다리는 동안 [종료]를 누름
    if (!r.ok) { serverLost = true; return show(); }
    serverLost = false;
    if (!r.data.session || r.data.session.session_id !== id || r.data.session.status !== 'RUNNING') {
      return finish(r.data.session);                              // 다른 곳에서 종료됨
    }
    session = r.data.session;
    applyEvents(r.data);
    show();
    if (session.camera_status !== cameraStatus()) await saveCameraStatus();
  } finally { polling = false; }
}

function applyEvents(d) {
  // event_id가 바뀐 경우에만 박스와 NG 알림을 갱신 (04 API-18)
  const e = d.latest_event;
  if (e && (!latest || latest.event_id !== e.event_id)) { latest = e; late = false; showNg(d.latest_ng); }
  if (pending && e && pending.id === e.event_id) pending = null;
}

// ------------------------------------------------------------ 시작·종료
function run(s, serverTime) {
  session = s; ended = false; notice = '';
  startedAt = Date.now() - (new Date(serverTime) - new Date(s.started_at));
  tickRuntime(); show();
  timers = [setInterval(tickRuntime, 1000), setInterval(poll, POLL_MS), setInterval(sendFrame, INTERVAL_MS)];
  sendFrame();                                                    // 첫 프레임은 바로 보냄
}

function finish(s) {
  timers.forEach(clearInterval);
  session = null; pending = null; late = false; serverLost = false; notice = ''; ended = true;
  if (s && s.ended_at) showRuntime((new Date(s.ended_at) - new Date(s.started_at)) / 1000);
  closeCamera(); show();
}

$('start-btn').addEventListener('click', async () => {
  $('start-btn').disabled = true;
  latest = null; ended = false; notice = '';
  showNg(null); showRuntime(0);
  if (!await openCamera()) { notice = '카메라 연결 끊김'; return show(); }
  const r = await apiFetch(URL_LIVE, { method: 'POST', body: { device_id: Number($('camera-select').value) } });
  if (!r.ok) { closeCamera(); notice = r.message || '검사를 시작하지 못했습니다'; return show(); }
  run(r.data, r.data.started_at);
});

$('end-btn').addEventListener('click', async () => {
  $('end-btn').disabled = true;
  const r = await apiFetch(URL_LIVE + session.session_id + '/end/', { method: 'POST' });
  if (r.ok) return finish(r.data);
  if (r.status === 0) serverLost = true;
  show(); poll();                                                 // 이미 끝난 세션이면 poll()이 정리
});

$('reconnect-btn').addEventListener('click', async () => {
  $('reconnect-btn').disabled = true;
  if (await openCamera()) { await saveCameraStatus(); sendFrame(); }
  $('reconnect-btn').disabled = false;
  show();
});

$('camera-select').addEventListener('change', showCameraName);
function showCameraName() {
  const o = $('camera-select').selectedOptions[0];
  $('camera-name').textContent = o ? o.textContent : '-';
}

// ------------------------------------------------------------ 화면 진입·새로고침 복원
(async () => {
  if (!await bootAuth(['OPERATOR'])) return;
  const [devices, current] = await Promise.all([apiFetch('/api/devices/'), apiFetch(URL_LIVE + 'current/')]);
  if (!devices.ok || !current.ok) { notice = '불러오지 못했습니다'; return show(); }
  $('camera-select').replaceChildren(...devices.data.results.map(d => {
    const o = new Option(d.display_ref, d.id);
    o.disabled = d.config_status !== 'READY';
    return o;
  }));
  const s = current.data.session;
  if (s) $('camera-select').value = s.device_id;
  showCameraName();
  if (s) applyEvents(current.data);
  if (s && s.status === 'RUNNING') {
    await openCamera();
    run(s, current.data.server_time);
    saveCameraStatus();
  } else if (s) finish(s); else show();
})();
