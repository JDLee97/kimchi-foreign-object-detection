// [STEP 4 · 6회차] bootAuth: 화면이 열릴 때 refresh로 access·user를 받고 역할 확인 (05 1.4절)
async function bootAuth(allowedRoles) {
  const r = await refreshAccess();
  if (!r.ok) { location.href = '/login/'; return null; }
  if (!allowedRoles.includes(currentUser.role)) {
    location.href = HOME_BY_ROLE[currentUser.role] || '/login/';
    return null;
  }
  // 공통 헤더 (05 1.3절)
  document.getElementById('user-label').textContent =
    currentUser.name + ' (' + (ROLE_NAME[currentUser.role] || '-') + ')';
  document.getElementById('brand').href = HOME_BY_ROLE[currentUser.role];
  document.getElementById('logout-btn').addEventListener('click', logout);
  document.body.classList.remove('booting');
  return currentUser;
}

function busy(btn, on, label) {
  // 05 1.5절: 처리 중 버튼 비활성·"처리 중…", 끝나면 원래대로
  if (on) { btn.dataset.label = btn.textContent; btn.textContent = label || '처리 중…'; btn.disabled = true; }
  else { btn.textContent = btn.dataset.label || btn.textContent; btn.disabled = false; }
}
