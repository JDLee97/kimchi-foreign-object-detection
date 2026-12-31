// [STEP 4 · 6회차] 공통 요청 함수 (05 화면설계서 1.2절)
// - access 토큰은 메모리(변수)에만 둔다. refresh는 HttpOnly 쿠키라 JS가 못 읽음
// - refresh·logout에는 csrftoken 쿠키 값을 X-CSRFToken 헤더로 보냄
// - 401이면 refresh 한 번 하고 다시 시도
// - 오류 응답은 {status, error_code, message, job_id, data}로 정리
let accessToken = null;
let currentUser = null;
let refreshing = null;   // 진행 중인 토큰 갱신 (없으면 null)

function getCookie(name) {
  const m = document.cookie.match('(^|;)\\s*' + name + '=([^;]*)');
  return m ? decodeURIComponent(m[2]) : null;
}

async function parse(res) {
  let data = null;
  try { data = await res.json(); } catch (e) { data = null; }   // JSON 아닌 500 화면 등
  return {
    ok: res.ok, status: res.status, data: data,
    error_code: data && data.error_code ? data.error_code : null,
    message: data && data.message ? data.message : null,
    job_id: data && 'job_id' in data ? data.job_id : null,
  };
}

async function requestRefresh() {
  const res = await fetch('/api/auth/refresh/', {
    method: 'POST', credentials: 'same-origin',
    headers: { 'X-CSRFToken': getCookie('csrftoken') || '' },
  });
  const r = await parse(res);
  if (r.ok) { accessToken = r.data.access; currentUser = r.data.user; }
  return r;
}

// refresh 토큰은 한 번 쓰면 폐기됨 → 동시에 호출되면 요청은 1번만 보내고 결과를 같이 기다림
function refreshAccess() {
  if (!refreshing) {
    refreshing = requestRefresh().finally(() => { refreshing = null; });
  }
  return refreshing;
}

async function apiFetch(url, options = {}, retried = false) {
  const opts = { credentials: 'same-origin', ...options };
  opts.headers = { ...(options.headers || {}) };
  if (accessToken) opts.headers['Authorization'] = 'Bearer ' + accessToken;
  if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== 'string') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(opts.body);
  }
  let res;
  try {
    res = await fetch(url, opts);
  } catch (e) {
    return { ok: false, status: 0, data: null, error_code: 'NETWORK', message: '서버에 연결할 수 없습니다', job_id: null };
  }
  // 로그인 화면의 401은 '아이디·비밀번호 불일치'라 다시 로그인으로 보내지 않음 (보내면 오류 문구가 바로 사라짐)
  if (res.status === 401 && !retried && location.pathname !== '/login/') {
    const rr = await refreshAccess();
    if (rr.ok) return apiFetch(url, options, true);
    location.href = '/login/';
  }
  return parse(res);
}

async function logout() {
  try {
    await fetch('/api/auth/logout/', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'X-CSRFToken': getCookie('csrftoken') || '' },
    });
  } catch (e) { /* 서버 오류여도 화면에서는 로그아웃 처리 (H-03) */ }
  accessToken = null; currentUser = null;
  location.href = '/login/';
}

const HOME_BY_ROLE = { OPERATOR: '/inspect/photo/', ADMIN: '/manage/dashboard/' };
const ROLE_NAME = { OPERATOR: '작업자', ADMIN: '관리자' };
