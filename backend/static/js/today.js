// S05 검사 현황 (05 2.7절)
const $ = id => document.getElementById(id);
const IDS = { total: 'stat-total', ok: 'stat-ok', ng: 'stat-ng', unknown: 'stat-unknown', failed: 'stat-failed', in_progress: 'stat-progress' };

async function load() {
  $('today-message').textContent = '불러오는 중…';
  const r = await apiFetch('/api/inspections/today/');
  if (!r.ok) {
    Object.values(IDS).forEach(id => $(id).textContent = '-');      // 조회 실패는 '-' (0과 구별)
    $('today-message').textContent = '불러오지 못했습니다. 새로고침을 눌러 다시 시도하세요'; return;
  }
  const d = r.data;
  Object.entries(IDS).forEach(([k, id]) => $(id).textContent = d[k] ?? '-');   // 값이 없으면(null) '-'
  $('today-title').textContent = `오늘의 검사 현황 (${d.date} KST)`;
  if (d.total !== d.ok + d.ng + d.unknown + d.failed + d.in_progress) console.warn('합계 불일치', d);
  $('today-message').textContent = '기준 시각 ' + kstClock(d.as_of);
}
$('refresh-btn').addEventListener('click', load);
(async () => { if (await bootAuth(['OPERATOR'])) load(); })();
