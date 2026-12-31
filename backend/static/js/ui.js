// 여러 화면이 같이 쓰는 표시 함수
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt(0) + ';');   // 화면에 넣기 전 HTML 문자 막기
const num = v => v == null ? '-' : Number(v).toLocaleString('ko-KR');                       // 0은 0, 값 없음은 '-'
const pad = n => String(n).padStart(2, '0');

// 이물 유형: ai_model.class_map의 영어 이름 → 화면 이름·색
const CLASS_INFO = {
  leaf_paper: ['나뭇잎·종이', '#dc2626'], branch: ['나뭇가지', '#ea580c'], plastic_stone_metal: ['플라스틱·돌·금속', '#2563eb'],
  insect: ['벌레', '#7c3aed'], rubber_glove_unused: ['고무장갑', '#64748b'],
  disease_browning: ['병해·갈변', '#a16207'], green_onion_pepper: ['파·고추', '#15803d'],
};
const className = k => (CLASS_INFO[k] || [k])[0];
const classColor = k => (CLASS_INFO[k] || [k, '#475569'])[1];

// 유형별 개수 목록 (S03·S04)
function typeList(detections) {
  const counts = {};
  detections.forEach(d => counts[d.class_label] = (counts[d.class_label] || 0) + 1);
  const rows = Object.entries(counts).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return '<li>검출된 이물 없음</li>';
  return rows.map(([k, n]) => `<li><i class="swatch" style="background:${classColor(k)}"></i>${esc(className(k))}<b style="color:${classColor(k)}">${n}건</b></li>`).join('');
}

// 사진·영상 위에 BBox와 유형 이름 그리기. s = 원본 px → 표시 크기 비율, ox·oy = 여백
function paintBoxes(ctx, detections, s, ox = 0, oy = 0) {
  ctx.lineWidth = 3; ctx.font = '600 13px "Pretendard Variable", sans-serif';
  detections.forEach(d => {
    const [x1, y1, x2, y2] = d.bbox.map(v => v * s), text = className(d.class_label) + ' ' + d.confidence.toFixed(2);
    const top = y1 + oy, w = ctx.measureText(text).width + 10, ty = top >= 20 ? top - 20 : top;
    ctx.strokeStyle = ctx.fillStyle = classColor(d.class_label);
    ctx.strokeRect(x1 + ox, top, x2 - x1, y2 - y1);
    ctx.fillRect(x1 + ox - 1.5, ty, w, 20);
    ctx.fillStyle = '#fff'; ctx.fillText(text, x1 + ox + 4, ty + 14);
  });
}

// 시각·날짜 (한국 시간)
function kst(iso, withTime = true) {
  if (!iso) return '-';
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23' }).formatToParts(new Date(iso)).map(x => [x.type, x.value]));
  return withTime ? `${p.month}-${p.day} ${p.hour}:${p.minute}` : `${p.year}-${p.month}-${p.day}`;
}
const kstClock = iso => new Date(iso).toLocaleTimeString('en-GB', { timeZone: 'Asia/Seoul' });   // 14:35:05
const today = () => kst(new Date().toISOString(), false);
const addDays = (ymd, n) => { const d = new Date(ymd + 'T00:00:00Z'); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
