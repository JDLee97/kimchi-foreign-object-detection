// S09 회원·권한 (05 2.11절)
const $ = id => document.getElementById(id);
const STATUS = { PENDING: '승인 대기', ACTIVE: '활성', INACTIVE: '비활성' };
let pending = null;     // 확인 영역에 올린 변경

function msg(t, err) { $('users-message').textContent = t || ''; $('users-message').className = 'msg' + (err ? ' err' : ''); }

const COLOR = { PENDING: 'var(--warn)', ACTIVE: 'var(--ok)', INACTIVE: 'var(--sub)' };
function closeConfirm() { pending = null; $('confirm-box').classList.add('hidden'); }

async function load() {
  closeConfirm(); msg('불러오는 중…');
  const r = await apiFetch('/api/users/?status=' + $('status-filter').value);
  if (!r.ok) { msg('불러오지 못했습니다', true); return; }
  msg(r.data.count ? '' : $('status-filter').value === 'PENDING' ? '승인 대기 중인 회원이 없습니다' : '표시할 회원이 없습니다');
  $('user-list').innerHTML = r.data.results.map(u => {
    const self = u.id === currentUser.id ? 'disabled title="자기 계정은 바꿀 수 없습니다"' : '';
    const BTN = { PENDING: `<button class="sm approve-btn" ${u.role ? self : 'disabled'}>승인</button>`,
      ACTIVE: `<button class="sm sub deactivate-btn" ${self}>비활성화</button>`, INACTIVE: `<button class="sm sub activate-btn" ${self}>다시 활성화</button>` };
    return `
    <tr data-user-id="${u.id}" data-username="${esc(u.username)}" data-name="${esc(u.name)}" data-status="${u.account_status}" data-role="${u.role || ''}">
      <td>${esc(u.username)}</td><td>${esc(u.name)}</td><td>${kst(u.created_at, false)}</td>
      <td style="color:${COLOR[u.account_status]};font-weight:600">${STATUS[u.account_status]}</td>
      <td>${u.account_status === 'INACTIVE' ? (ROLE_NAME[u.role] || '—') : `<select class="role-select" aria-label="${esc(u.username)} 역할" ${self}>
        <option value="">역할 선택</option>
        ${Object.entries(ROLE_NAME).map(([k, v]) => `<option value="${k}" ${u.role === k ? 'selected' : ''}>${v}</option>`).join('')}
      </select>`}</td>
      <td>${BTN[u.account_status]}</td></tr>`;
  }).join('');
}

function ask(tr, body, text, note) {      // 확인 영역 열기 → [저장]을 눌러야 반영
  pending = { id: tr.dataset.userId, body };
  $('confirm-text').textContent = `${tr.dataset.username} (${tr.dataset.name}) ${text}`; $('confirm-note').textContent = note;
  $('confirm-box').classList.remove('hidden'); msg('');
}
// 역할 선택: 승인 대기 행은 [승인]이 켜지고, 활성 행은 바로 역할 변경 확인 영역이 열림
$('user-list').addEventListener('change', e => {
  const tr = e.target.closest('tr'), role = e.target.value;
  closeConfirm();
  if (tr.dataset.status === 'PENDING') { tr.querySelector('.approve-btn').disabled = !role; return; }
  if (!role) { e.target.value = tr.dataset.role; return; }
  if (role !== tr.dataset.role) ask(tr, { role }, `계정의 역할을 "${ROLE_NAME[role]}"(으)로 바꿉니다.`, '저장하면 바뀐 역할의 화면만 사용할 수 있습니다.');
});
$('user-list').addEventListener('click', e => {
  const tr = e.target.closest('tr'); if (!tr || e.target.tagName !== 'BUTTON') return;
  const c = e.target.classList;
  if (c.contains('approve-btn')) {
    const role = tr.querySelector('.role-select').value;
    ask(tr, { account_status: 'ACTIVE', role }, `계정을 "${ROLE_NAME[role]}"(으)로 승인합니다.`, '승인하면 이 계정은 바로 로그인할 수 있습니다.');
  } else if (c.contains('deactivate-btn')) ask(tr, { account_status: 'INACTIVE' }, '계정을 비활성화합니다.', '저장하면 이 계정은 로그인할 수 없습니다.');
  else ask(tr, { account_status: 'ACTIVE' }, '계정을 다시 활성화합니다.', '저장하면 이 계정은 다시 로그인할 수 있습니다.');
});

$('confirm-cancel').addEventListener('click', load);      // 고르던 역할도 원래대로
$('confirm-save').addEventListener('click', async () => {
  const btn = $('confirm-save'); btn.disabled = true;
  const r = await apiFetch('/api/users/' + pending.id + '/', { method: 'PATCH', body: pending.body });
  btn.disabled = false; $('confirm-box').classList.add('hidden');
  if (r.ok) { await load(); msg('저장했습니다'); $('users-message').classList.add('ok'); }
  else msg(r.error_code === 'SELF_CHANGE_FORBIDDEN' ? '자기 계정은 바꿀 수 없습니다' : (r.message || '저장하지 못했습니다'), true);
});
$('search-btn').addEventListener('click', load);

(async () => { if (await bootAuth(['ADMIN'])) load(); })();
