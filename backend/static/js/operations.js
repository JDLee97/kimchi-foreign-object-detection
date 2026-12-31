// S07 장치·데이터 운영 (05 2.9절·3.8절, API-16, 23~26)
const $ = id => document.getElementById(id);
const STEPS = [['bronze', 'Bronze', 'Bronze 추출'], ['silver', 'Silver', 'Silver 정제'], ['gold', 'Gold', 'Gold 집계'], ['publish', '게시', '게시']];
const STATUS = { SUCCESS: ['성공', 'ok', '✓ '], FAILED: ['실패', 'ng', '✕ '], RUNNING: ['진행 중', 'run', '… '] };
const st = s => STATUS[s] || ['대기', '', ''];
const shortId = id => String(id).slice(0, 8);
let retryId = null, timer = null;

function msg(t, err) { $('run-message').textContent = t || ''; $('run-message').className = 'msg' + (err ? ' err' : '') + (t ? '' : ' hidden'); }

async function loadDevices() {
  const r = await apiFetch('/api/devices/');
  $('device-list').innerHTML = !r.ok ? '<tr><td colspan="4">카메라 목록을 불러오지 못했습니다</td></tr>' :
    r.data.results.map(d => `<tr><td>${esc(d.camera_ref)}</td><td>${esc(d.display_ref)}</td>
      <td><span class="pill ${d.config_status === 'READY' ? 'ok' : 'ng'}">${d.config_status === 'READY' ? '설정 완료' : '설정 전'}</span></td>
      <td>${kst(d.last_connected_at)}</td></tr>`).join('') || '<tr><td colspan="4">등록된 카메라가 없습니다</td></tr>';
}

async function loadRuns() {
  clearTimeout(timer);
  const r = await apiFetch('/api/pipeline-runs/');
  if (!r.ok) return msg('실행 이력을 불러오지 못했습니다', true);
  const { latest_success: ok, results: runs } = r.data;
  $('publish-text').textContent = ok ? `최근 성공 ${shortId(ok.run_id)} · 기준 시각 ${kst(ok.cutoff_at)} · ${ok.output_dir} (${num(ok.row_count)}행)` : '아직 게시된 결과가 없습니다';

  // 실행 이력: 실패한 실행을 다시 처리했으면 그 결과를 이어서 표시
  const redo = run => runs.find(x => x.retry_of_run_id === run.run_id);
  $('run-history').innerHTML = runs.filter(x => !x.retry_of_run_id).slice(0, 3).map(x => {
    const again = redo(x), text = `${kst(x.started_at)} ${st(x.status)[0]}${x.error_code ? ' (' + esc(x.error_code) + ')' : ''}${again ? ' → 재처리 ' + st(again.status)[0] : ''}`;
    return `<p class="${x.status === 'FAILED' ? 'bad' : ''}">${text}</p>`;
  }).join('') || '<p>실행 이력이 없습니다</p>';
  const busyRun = runs.some(x => x.status === 'RUNNING'), failed = runs.find(x => x.status === 'FAILED' && !redo(x));
  retryId = failed ? failed.run_id : null;
  $('retry-run-btn').disabled = busyRun || !failed; $('run-btn').disabled = busyRun; $('run-btn').textContent = busyRun ? '실행 중…' : '실행';

  await loadDetail(runs[0]);
  if (busyRun) timer = setTimeout(loadRuns, 3000);      // 실행 중이면 3초마다 다시 조회
}

async function loadDetail(run) {
  let d = { checkpoint: {}, quality: null };
  if (run) {
    const r = await apiFetch('/api/pipeline-runs/' + run.run_id + '/');
    if (!r.ok) return msg('실행 상세를 불러오지 못했습니다', true);
    d = r.data;
  }
  $('run-id').textContent = run ? '실행 ID ' + shortId(run.run_id) : '';
  const cp = k => (d.checkpoint && d.checkpoint[k]) || {};
  $('steps').innerHTML = STEPS.map(([k, , name]) => { const [t, , mark] = st(cp(k).status); return `<div class="step ${STATUS[cp(k).status] ? cp(k).status : ''}"><b>${name}</b>${mark}${t}</div>`; }).join('<i>→</i>');
  $('step-list').innerHTML = STEPS.slice(0, 3).map(([k, name]) => {
    const c = cp(k), [t, cls] = st(c.status);
    return `<tr><td>${name}</td><td><span class="pill ${cls}">${t}</span></td><td>${num(c.in)}</td><td>${num(c.out)}</td><td>${num(c.excluded)}</td><td>${esc(c.error || '-')}</td></tr>`;
  }).join('');
  const q = d.quality, pill = $('quality-pill');
  $('quality-text').textContent = q ? `원천 ${num(q.source)} = 정제 ${num(q.clean)} + 제외 ${num(q.excluded)}` : '-';
  pill.className = q ? 'pill ' + (q.matched ? 'ok' : 'ng') : 'hidden'; pill.textContent = q ? (q.matched ? '일치' : '불일치 · 게시 안 함') : '';
  if (q && !q.matched) $('quality-text').textContent = `원천 ${num(q.source)} ≠ 정제 ${num(q.clean)} + 제외 ${num(q.excluded)}`;
  $('dead-letter').textContent = q ? `Dead Letter ${num(q.dead_letter)}건 (검증 실패 데이터 분리 보관)` : '';
}

async function submit(btn, url, body) {
  btn.disabled = true; msg('');
  const r = await apiFetch(url, { method: 'POST', body });
  if (!r.ok) msg(r.error_code === 'RUN_IN_PROGRESS' ? '이미 실행 중인 집계가 있습니다' : (r.message || '실행하지 못했습니다'), true);
  else msg('집계를 시작했습니다');
  await loadRuns();
}
$('run-btn').addEventListener('click', () => {
  const date_from = $('date-from').value, date_to = $('date-to').value;
  if (!date_from || !date_to || date_from > date_to) return msg('집계 기간을 확인하세요', true);
  submit($('run-btn'), '/api/pipeline-runs/', { scope: { date_from, date_to } });
});
$('retry-run-btn').addEventListener('click', () => submit($('retry-run-btn'), '/api/pipeline-runs/' + retryId + '/retry/'));

(async () => {
  if (!await bootAuth(['ADMIN'])) return;
  $('date-to').value = today(); $('date-from').value = addDays(today(), -6);
  if (apiReady('live')) loadDevices();
  if (apiReady('pipeline')) loadRuns();
})();
