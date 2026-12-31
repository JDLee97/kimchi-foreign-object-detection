// S02 회원가입 (05 3절)
const $ = id => document.getElementById(id);
const msg = $('signup-message');
let checkedName = null;      // 중복 확인 통과한 아이디

function show(text, isErr) { msg.textContent = text; msg.className = 'box-msg' + (isErr ? ' err' : ''); }

$('signup-username').addEventListener('input', () => {    // 아이디 바꾸면 확인 초기화
  checkedName = null; $('signup-btn').disabled = true; show('');
});

$('check-username-btn').addEventListener('click', async () => {
  const u = $('signup-username').value.trim();
  const r = await apiFetch('/api/auth/username-check/?username=' + encodeURIComponent(u));
  if (!r.ok) { show(r.message || '아이디 형식을 확인하세요', true); return; }
  if (r.data.available) { checkedName = u; $('signup-btn').disabled = false; show('사용할 수 있는 아이디입니다'); }
  else show('이미 사용 중인 아이디입니다', true);
});

// 비밀번호 확인: 입력할 때마다 일치 여부 표시 (S02-03)
function showMatch() {
  const a = $('signup-password').value, b = $('signup-password-confirm').value, el = $('password-match');
  el.textContent = !b ? '' : a === b ? '비밀번호가 일치합니다' : '비밀번호가 일치하지 않습니다';
  el.style.color = a === b ? 'var(--ok)' : 'var(--ng)';
}
['signup-password', 'signup-password-confirm'].forEach(id => $(id).addEventListener('input', showMatch));

$('signup-btn').addEventListener('click', async () => {
  if ($('signup-password').value !== $('signup-password-confirm').value) { show('비밀번호가 일치하지 않습니다', true); return; }
  if (!$('signup-password').value) { show('비밀번호를 입력하세요', true); return; }
  if (!$('signup-name').value.trim()) { show('이름을 입력하세요', true); return; }
  if (!$('signup-email').value.trim()) { show('이메일을 입력하세요', true); return; }
  const btn = $('signup-btn');
  busy(btn, true);
  const r = await apiFetch('/api/auth/register/', { method: 'POST', body: {
    username: checkedName, password: $('signup-password').value,
    password_confirm: $('signup-password-confirm').value, name: $('signup-name').value,
    email: $('signup-email').value.trim(),
  }});
  busy(btn, false);
  if (r.status === 201) {
    show('가입 신청 완료. 관리자 승인 후 로그인할 수 있습니다');
    setTimeout(() => location.href = '/login/', 3000);
    return;
  }
  if (r.error_code === 'USERNAME_TAKEN') { checkedName = null; btn.disabled = true; }
  // VALIDATION_ERROR면 칸별 오류(fields)를 한 줄로 보여줌
  const f = r.data && r.data.fields;
  const first = f ? Object.values(f).flat()[0] : null;
  show((first && (first.toString())) || r.message || '가입하지 못했습니다', true);
});

function busy(btn, on) { btn.disabled = on; btn.textContent = on ? '처리 중…' : '가입하기'; }
