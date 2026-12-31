// 서버 API가 준비됐는지 표시 (S04·S06·S07·S08).
// false인 동안 화면의 data-api 칸은 '코드 작성 필요'로 두고 버튼을 막음. 서버에 요청하지 않음.
// ▶ API가 main에 들어오면 해당 줄만 true로 바꾸기. 요청·표시 코드는 04 API명세서대로 이미 작성돼 있음
const API_READY = {
  live: false,        // API-16~21 카메라 목록, 실시간 세션 (S04, S07 카메라 표)
  dashboard: false,   // API-22    일별 현황 (S06)
  pipeline: false,    // API-23~26 집계 실행·이력·재처리 (S07)
  models: false,      // API-27~29 모델 목록·분포·활성화 (S08)
};
const API_NAME = { live: 'API-16~21', dashboard: 'API-22', pipeline: 'API-23~26', models: 'API-27~29' };

function apiReady(key) {
  if (API_READY[key]) return true;
  document.querySelectorAll(`[data-api="${key}"]`).forEach(el => {
    const text = `코드 작성 필요 (${API_NAME[key]})`;
    if (el.matches('button, input, select')) { el.disabled = true; el.title = text; }
    else if (el.tagName === 'TBODY') el.innerHTML = `<tr><td class="todo" colspan="${el.closest('table').querySelectorAll('th').length}">${text}</td></tr>`;
    else { el.textContent = text; el.classList.add('todo'); }
  });
  return false;
}
