// S04 회원 및 권한 관리 (05 5절)
const $ = id => document.getElementById(id);
const STATUS = { PENDING: '승인 대기', ACTIVE: '활성', INACTIVE: '비활성' };
let pending = null;     // 확인 영역에 올린 변경

function msg(t, err) { $('users-message').textContent = t || ''; $('users-message').className = 'msg' + (err === 'ok' ? ' ok' : err ? ' err' : ''); }

async function load() {
  msg('불러오는 중…');
  const r = await apiFetch('/api/users/?status=' + $('status-filter').value);
  if (!r.ok) { msg('불러오지 못했습니다', true); return; }
  msg(r.data.count ? '' : '표시할 데이터가 없습니다');
  $('user-list').innerHTML = r.data.results.map(u => `
    <tr data-user-id="${u.id}" data-username="${escapeHtml(u.username)}">
      <td>${escapeHtml(u.username)}</td><td>${escapeHtml(u.name)}</td><td>${new Date(u.created_at).toLocaleDateString('ko-KR')}</td>
      <td class="${u.account_status}">${STATUS[u.account_status]}</td>
      <td><select class="role-select">
        <option value="">역할 선택</option>
        ${Object.entries(ROLE_NAME).map(([k, v]) => `<option value="${k}" ${u.role === k ? 'selected' : ''}>${v}</option>`).join('')}
      </select></td>
      <td>
        ${u.account_status === 'PENDING' ? '<button class="approve-btn" disabled>승인</button>' : ''}
        ${u.account_status === 'ACTIVE' ? '<button class="role-change-btn sub">역할 변경</button> <button class="deactivate-btn sub">비활성화</button>' : ''}
        ${u.account_status === 'INACTIVE' ? '<button class="activate-btn sub">다시 활성화</button>' : ''}
      </td></tr>`).join('');
}

// 승인 대기 행은 역할을 골라야 승인 가능 (05 S09-04)
$('user-list').addEventListener('change', e => {
  const btn = e.target.closest('tr').querySelector('.approve-btn');
  if (btn) btn.disabled = !e.target.value;
});

$('user-list').addEventListener('click', e => {
  const tr = e.target.closest('tr'); if (!tr || e.target.tagName !== 'BUTTON') return;
  const role = tr.querySelector('.role-select').value, name = tr.dataset.username;
  const cls = e.target.className;
  if (cls.includes('approve-btn')) {
    if (!role) return msg('역할을 선택하세요', true);
    pending = { id: tr.dataset.userId, body: { account_status: 'ACTIVE', role }, text: `${name}을(를) ${ROLE_NAME[role]}(으)로 승인합니다` };
  } else if (cls.includes('role-change-btn')) {
    pending = { id: tr.dataset.userId, body: { role }, text: `${name}의 역할을 ${ROLE_NAME[role]}(으)로 바꿉니다` };
  } else if (cls.includes('deactivate-btn')) {
    pending = { id: tr.dataset.userId, body: { account_status: 'INACTIVE' }, text: `${name}을(를) 비활성화합니다` };
  } else if (cls.includes('activate-btn')) {
    pending = { id: tr.dataset.userId, body: { account_status: 'ACTIVE' }, text: `${name}을(를) 다시 활성화합니다` };
  }
  $('confirm-text').textContent = pending.text; $('confirm-box').classList.remove('hidden'); msg('');
});

$('confirm-cancel').addEventListener('click', () => { pending = null; $('confirm-box').classList.add('hidden'); });
$('confirm-save').addEventListener('click', async () => {
  const btn = $('confirm-save'); btn.disabled = true;
  const r = await apiFetch('/api/users/' + pending.id + '/', { method: 'PATCH', body: pending.body });
  btn.disabled = false; $('confirm-box').classList.add('hidden');
  if (r.ok) { await load(); msg('저장했습니다', 'ok'); }
  else msg(r.error_code === 'SELF_CHANGE_FORBIDDEN' ? '자기 계정은 바꿀 수 없습니다' : (r.message || '저장하지 못했습니다'), true);
});
$('search-btn').addEventListener('click', load);

(async () => { if (await bootAuth(['ADMIN'])) load(); })();
