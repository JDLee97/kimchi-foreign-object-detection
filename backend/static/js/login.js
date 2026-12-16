// S01 로그인 (05 2절 ⑤ 동작 설계)
const btn = document.getElementById('login-btn');
const msg = document.getElementById('login-message');
const MSG = {
  INVALID_CREDENTIALS: '아이디 또는 비밀번호가 맞지 않습니다',
  ACCOUNT_PENDING: '관리자 승인 대기 중입니다',
  ACCOUNT_INACTIVE: '사용이 중지된 계정입니다',
};

async function doLogin() {
  const username = document.getElementById('login-username').value.trim();
  const password = document.getElementById('login-password').value;
  msg.className = 'msg err';
  if (!username || !password) { msg.textContent = '아이디와 비밀번호를 입력하세요'; return; }
  btn.disabled = true;
  const r = await apiFetch('/api/auth/login/', { method: 'POST', body: { username, password } });
  btn.disabled = false;
  if (r.ok) {
    // access는 메모리에 저장되지만, 화면을 옮기면 사라짐 → 다음 화면이 bootAuth(refresh)로 다시 받음
    location.href = HOME_BY_ROLE[r.data.user.role] || '/login/';
    return;
  }
  msg.textContent = MSG[r.error_code] || r.message || '로그인하지 못했습니다';
}
btn.addEventListener('click', doLogin);
document.getElementById('login-password').addEventListener('keydown', e => { if (e.key === 'Enter') doLogin(); });
