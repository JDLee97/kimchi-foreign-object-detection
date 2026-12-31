// S08 AI 모델 (05 2.10절·3.9절, API-27~29)
const $ = id => document.getElementById(id);
const STATE = { CANDIDATE: ['후보', 'warn'], ACTIVE: ['적용 중', 'ok'], PREVIOUS: ['이전', ''] };
let models = [], target = null;

function msg(t, cls) { $('model-message').textContent = t || ''; $('model-message').className = 'msg ' + (cls || ''); }
const dataset = m => (m.training_info && m.training_info.dataset) || '-';

async function load() {
  const [a, b] = await Promise.all([apiFetch('/api/models/'), apiFetch('/api/models/distribution/?days=30')]);
  if (!a.ok) msg('모델 목록을 불러오지 못했습니다', 'err');
  models = a.ok ? a.data.results : [];
  $('model-list').innerHTML = models.map(m => `
    <tr class="${m.state === 'ACTIVE' ? 'active-model' : ''}" data-id="${esc(m.id)}">
      <td>${esc(m.model_key)}</td><td><b>${esc(m.model_version)}</b></td><td><span class="pill ${STATE[m.state][1]}">${STATE[m.state][0]}</span></td>
      <td>${esc(dataset(m))}</td><td>${num(m.inspection_count)}건</td><td>${m.applied_at ? kst(m.applied_at, false) : '-'}</td>
      <td><button class="sm sub" data-act="detail">상세</button>
        ${m.state === 'CANDIDATE' ? '<button class="sm" data-act="apply">활성화</button>' : m.state === 'PREVIOUS' ? '<button class="sm sub" data-act="apply">되돌리기</button>' : ''}</td></tr>`).join('') ||
    '<tr><td colspan="7">표시할 모델이 없습니다</td></tr>';
  const rows = b.ok ? b.data.results : [];
  $('dist-list').innerHTML = rows.map(d => `<tr><td><b>${esc(d.model_version)}</b></td><td>${num(d.total)}</td><td>${num(d.ok)}</td><td>${num(d.ng)}</td>
    <td>${num(d.unknown)}</td><td>${num(d.failed)}</td><td class="bad">${d.unknown_rate == null ? '-' : d.unknown_rate + '%'}</td></tr>`).join('') ||
    `<tr><td colspan="7">${b.ok ? '최근 30일 검사가 없습니다' : '판정 분포를 불러오지 못했습니다'}</td></tr>`;
  $('dist-bars').innerHTML = rows.filter(d => d.total).map(d => {
    const part = (n, color, text) => `<i style="width:${n / d.total * 100}%;background:${color}" title="${text} ${num(n)}건">${text === 'OK' && n / d.total > .2 ? 'OK ' + Math.floor(n / d.total * 100) + '%&nbsp;&nbsp;' : ''}</i>`;
    return `<div class="dist-row"><span>${esc(d.model_version)}</span><div class="dist-bar">${part(d.ok, '#16a34a', 'OK')}${part(d.ng, '#dc2626', 'NG')}${part(d.unknown, '#eab308', 'UNKNOWN')}</div></div>`;
  }).join('');
}

$('model-list').addEventListener('click', e => {
  const act = e.target.dataset.act; if (!act) return;
  const m = models.find(x => String(x.id) === e.target.closest('tr').dataset.id), active = models.find(x => x.state === 'ACTIVE');
  const apply = act === 'apply'; target = apply ? m : null;
  $('dialog-title').textContent = apply ? `${m.model_version} 모델을 적용할까요?` : `${m.model_key} ${m.model_version}`;
  $('dialog-body').innerHTML = apply ?
    `<p>${active ? '지금 적용 중인 ' + esc(active.model_version) + '은(는) \'이전\' 상태로 바뀝니다. ' : ''}실시간 검사 중에는 바꿀 수 없습니다.</p>` :
    `<dl><dt>적용 상태</dt><dd>${STATE[m.state][0]}</dd><dt>학습 데이터</dt><dd>${esc(dataset(m))}</dd><dt>운영 검사 수</dt><dd>${num(m.inspection_count)}건</dd><dt>적용일</dt><dd>${m.applied_at ? kst(m.applied_at, false) : '-'}</dd></dl>`;
  $('dialog-cancel').textContent = apply ? '취소' : '닫기'; $('dialog-ok').classList.toggle('hidden', !apply);
  $('model-dialog').showModal();
});
$('dialog-cancel').addEventListener('click', () => $('model-dialog').close());
$('dialog-ok').addEventListener('click', async () => {
  const btn = $('dialog-ok'); busy(btn, true);
  const r = await apiFetch('/api/models/' + target.id + '/activate/', { method: 'POST' });
  busy(btn, false); $('model-dialog').close();
  if (r.ok) { await load(); return msg(`${r.data.model_version} 모델을 적용했습니다`, 'ok'); }
  msg({ SESSION_RUNNING: '실시간 검사 중에는 모델을 바꿀 수 없습니다', MODEL_NOT_LOADED: 'AI 서버에 새 모델이 없어 기존 모델을 유지합니다' }[r.error_code] || r.message || '적용하지 못했습니다. 기존 모델을 유지합니다', 'err');
});

(async () => { if (await bootAuth(['ADMIN']) && apiReady('models')) load(); })();
