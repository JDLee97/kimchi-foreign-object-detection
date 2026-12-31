// S06 현황 (05 2.8절·3.7절, API-22)
const $ = id => document.getElementById(id);
const KEYS = ['total', 'ok', 'ng', 'unknown', 'ng_rate'];

function card(key, value, none) {      // 값이 없으면(null) '확인 불가' 회색. FAILED는 항상 '-'
  const b = $('d-' + key), missing = value == null;
  b.textContent = missing ? none : num(value);
  b.nextElementSibling.classList.toggle('hidden', missing);
  b.parentElement.classList.toggle('none', missing && none !== '-');
}

async function load() {
  const btn = $('search-btn'); busy(btn, true, '조회 중…');
  const r = await apiFetch('/api/dashboard/daily/?date=' + $('date-input').value);
  busy(btn, false);
  $('dash-message').classList.toggle('hidden', r.ok);
  const d = r.ok ? r.data : { ng_rate_7d: [], defects: [] };
  if (!r.ok) $('dash-message').textContent = '현황을 불러오지 못했습니다. ' + (r.message || '다시 조회해 주세요');
  KEYS.forEach(k => card(k, d[k], '확인 불가')); card('failed', d.failed, '-');
  $('cutoff-pill').className = 'pill ' + (!d.cutoff_at ? '' : d.is_latest ? 'ok' : 'warn');
  $('cutoff-pill').textContent = !d.cutoff_at ? '집계 기준 -' : '집계 기준 ' + kst(d.cutoff_at) + (d.is_latest ? ' · 최신' : ' · 집계 이후 검사는 빠져 있음');
  drawLine(d.ng_rate_7d); drawBars(d.defects);
}

function drawLine(rows) {
  if (!rows.length) { $('line-chart').innerHTML = '<p class="note">표시할 데이터가 없습니다</p>'; return; }
  const max = Math.max(6, Math.ceil(Math.max(...rows.map(r => r.ng_rate ?? 0)) / 6) * 6);     // 눈금은 6% 단위
  const X = i => 57 + i * (630 / Math.max(1, rows.length - 1)), Y = v => 200 - v / max * 180;
  let svg = '', path = '', pen = false;
  [0, max / 2, max].forEach(v => svg += `<line x1="33" x2="705" y1="${Y(v)}" y2="${Y(v)}" stroke="${v ? '#f1f5f9' : '#cbd5e1'}"/><text x="22" y="${Y(v) + 4}" text-anchor="end" font-size="11" fill="#64748b">${v}%</text>`);
  rows.forEach((r, i) => { if (r.ng_rate == null) { pen = false; return; } path += (pen ? 'L' : 'M') + X(i) + ' ' + Y(r.ng_rate); pen = true; });
  svg += `<path d="${path}" fill="none" stroke="#dc2626" stroke-width="2"/>`;
  rows.forEach((r, i) => {
    const empty = r.ng_rate == null, last = i === rows.length - 1;
    svg += `<circle cx="${X(i)}" cy="${Y(r.ng_rate ?? 0)}" r="4.5" fill="#fff" stroke="${empty ? '#94a3b8' : '#dc2626'}" stroke-width="2" ${empty ? 'stroke-dasharray="2 2"' : ''}><title>${esc(r.date)} ${empty ? '데이터 없음' : r.ng_rate + '%'}</title></circle>`;
    svg += `<text x="${X(i)}" y="231" text-anchor="middle" font-size="11" fill="#475569">${Number(r.date.slice(8))}일</text>`;
    if (last && !empty) svg += `<text x="${X(i)}" y="${Y(r.ng_rate) - 14}" text-anchor="middle" font-size="12" font-weight="700" fill="#dc2626">${r.ng_rate}%</text>`;
  });
  $('line-chart').innerHTML = `<svg viewBox="-16 8 736 232" role="img" aria-label="최근 7일 NG 비율 꺾은선 그래프">${svg}</svg>`;
}

function drawBars(rows) {
  if (!rows.length) { $('defect-bars').innerHTML = '<p class="note">검출된 이물이 없습니다 (0개)</p>'; return; }
  const max = Math.max(1, ...rows.map(r => r.box_count));
  $('defect-bars').innerHTML = [...rows].sort((a, b) => b.box_count - a.box_count).map(r => {
    const c = classColor(r.class_label);
    return `<div class="bar-row"><span>${esc(className(r.class_label))}</span><div><i class="bar" style="width:calc((100% - 60px) * ${r.box_count / max});background:${c}"></i><span style="color:${c}">${num(r.box_count)}개</span></div></div>`;
  }).join('');
}

$('search-btn').addEventListener('click', load);
(async () => {
  if (!await bootAuth(['ADMIN'])) return;
  $('date-input').value = $('date-input').max = today();
  if (apiReady('dashboard')) load();
})();
