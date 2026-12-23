// S05 검사 현황 (05 2.7절). 실시간 검사만 셈
const $ = id => document.getElementById(id);
const IDS = { total: 'stat-total', ok: 'stat-ok', ng: 'stat-ng', unknown: 'stat-unknown', failed: 'stat-failed', in_progress: 'stat-progress' };

async function load() {
  $('today-message').textContent = '';
  const r = await apiFetch('/api/inspections/today/');
  // 조회 실패와 값 없음(null)은 '-', 0건은 0
  Object.entries(IDS).forEach(([k, id]) => $(id).textContent = r.ok ? r.data[k] ?? '-' : '-');
  if (!r.ok) { $('today-message').textContent = '불러오지 못했습니다. 새로고침을 눌러 다시 시도하세요'; return; }
  $('today-title').textContent = `오늘의 검사 현황 (${r.data.date} KST)`;
}
$('refresh-btn').addEventListener('click', load);
(async () => { if (await bootAuth(['OPERATOR'])) load(); })();
