"""Tek dosyalık HTML panel: yarın üretim + tüketim, mesaj, model karşılaştırması.

Sunucu gerektirmez; result.json içeriği sayfaya gömülür. Grafikler bağımlılıksız
SVG ile çizilir (çevrimdışı çalışır), açık/koyu temaya uyumludur. Streamlit'e geçilirse aynı result.json kullanılır.
"""

import json
from pathlib import Path

TEMPLATE = r"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zenith · Yarın Üretim Tahmini</title>
<style>
.viz-root {
  color-scheme: light;
  --surface-0: #f6f6f4; --surface-1: #ffffff; --border: #e3e3e0;
  --text-primary: #191919; --text-secondary: #666666;
  --grid: #ececea; --axis: #b5b5b0;
  --prod: #257de0; --load: #f47230; --model: #00b894;
  --good: #0aac23; --warning: #fbb315; --critical: #dc3c3d;
  --demo-bg: #fff4d6; --demo-ink: #7a5300;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --surface-0: #111111; --surface-1: #191919; --border: #2e2e2e;
    --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #262626; --axis: #4a4a4a;
    --prod: #338ced; --load: #e76624; --model: #00a888;
    --demo-bg: #3a2e0c; --demo-ink: #f5d27a;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --surface-0: #111111; --surface-1: #191919; --border: #2e2e2e;
  --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #262626; --axis: #4a4a4a;
  --prod: #338ced; --load: #e76624; --model: #00a888;
  --demo-bg: #3a2e0c; --demo-ink: #f5d27a;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root { background: var(--surface-0); color: var(--text-primary); min-height: 100vh;
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; padding: 24px 16px 48px; }
.wrap { max-width: 1040px; margin: 0 auto; display: grid; gap: 16px; }
header h1 { font-size: 22px; margin: 0 0 4px; font-weight: 650; }
header p { margin: 0; color: var(--text-secondary); }
.demo { background: var(--demo-bg); color: var(--demo-ink); border-radius: 8px; padding: 8px 12px; font-size: 13.5px; }
.card { background: var(--surface-1); border: 1px solid var(--border); border-radius: 12px; padding: 18px 20px; }
.card h2 { font-size: 15px; margin: 0 0 4px; font-weight: 650; }
.card .sub { color: var(--text-secondary); font-size: 13px; margin: 0 0 12px; }
.verdict { display: inline-flex; align-items: center; gap: 8px; font-weight: 700; font-size: 14px;
  padding: 4px 12px 4px 8px; border-radius: 999px; border: 1.5px solid currentColor; }
.verdict svg { width: 18px; height: 18px; }
.msg { font-size: 16.5px; line-height: 1.6; margin: 12px 0 0; }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 12px; }
.tile .label { color: var(--text-secondary); font-size: 13px; }
.tile .value { font-size: 26px; font-weight: 650; font-variant-numeric: tabular-nums; }
.tile .note { color: var(--text-secondary); font-size: 12.5px; }
.chart-box { position: relative; height: 320px; }
.chart-box svg { display: block; width: 100%; height: 100%; overflow: visible; }
.chart-box text { font-size: 12px; fill: var(--text-secondary); font-variant-numeric: tabular-nums; }
.tip { position: absolute; pointer-events: none; background: var(--surface-1); border: 1px solid var(--border);
  border-radius: 8px; padding: 8px 10px; font-size: 13px; box-shadow: 0 2px 10px rgba(0,0,0,.08);
  white-space: nowrap; display: none; z-index: 2; }
.tip b { display: block; margin-bottom: 4px; }
.tip i { display: inline-block; width: 10px; height: 3px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
.legend { display: flex; flex-wrap: wrap; gap: 16px; font-size: 13px; color: var(--text-secondary); margin-bottom: 8px; }
.legend span { display: inline-flex; align-items: center; gap: 6px; }
.sw { width: 18px; height: 0; border-top: 2.5px solid; display: inline-block; }
.sw.band { height: 10px; border: none; border-radius: 3px; opacity: .35; }
.sw.dash { border-top-style: dashed; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; font-size: 14px; }
th, td { text-align: right; padding: 8px 10px; border-bottom: 1px solid var(--border); }
th:first-child, td:first-child { text-align: left; }
th { color: var(--text-secondary); font-weight: 600; font-size: 12.5px; }
tr.best td { font-weight: 650; }
.foot { color: var(--text-secondary); font-size: 13px; }
.foot li { margin: 4px 0; }
</style>
</head>
<body>
<div class="viz-root">
<div class="wrap">
  <header>
    <h1 id="title"></h1>
    <p id="subtitle"></p>
  </header>
  <div class="demo" id="demo" hidden></div>

  <section class="card" aria-label="Yarın için mesaj">
    <span class="verdict" id="verdict"></span>
    <p class="msg" id="msg"></p>
  </section>

  <section class="tiles" id="tiles"></section>

  <section class="card">
    <h2 id="tomorrowTitle">Yarın: üretim ve tüketim, 15 dakikalık</h2>
    <p class="sub">Bant, üretimin %80 olasılıkla düşeceği aralık (P10–P90).</p>
    <div class="legend">
      <span><i class="sw" style="border-color:var(--prod)"></i>Tahmini üretim (P50)</span>
      <span><i class="sw band" style="background:var(--prod)"></i>Olası aralık (P10–P90)</span>
      <span><i class="sw" style="border-color:var(--load)"></i>Planlanan tüketim</span>
      <span id="actualLegend" hidden><i class="sw dash" style="border-color:var(--model)"></i>Gerçekleşen üretim</span>
    </div>
    <div class="chart-box" id="cTomorrow" role="img" aria-label="Yarın için 15 dakikalık üretim tahmini ve tüketim"></div>
  </section>

  <section class="card">
    <h2>Son 7 gün: tahmin ne kadar tuttu?</h2>
    <p class="sub">Test döneminden; model bu günleri eğitimde görmedi.</p>
    <div class="legend">
      <span><i class="sw" style="border-color:var(--prod)"></i>Gerçek üretim</span>
      <span><i class="sw dash" style="border-color:var(--model)"></i>AI tahmini (P50)</span>
      <span><i class="sw" style="border-color:var(--load)"></i>Tüketim</span>
    </div>
    <div class="chart-box" id="cRecent" role="img" aria-label="Son yedi günde gerçek üretim, AI tahmini ve tüketim"></div>
  </section>

  <section class="card">
    <h2>Model karşılaştırması</h2>
    <p class="sub" id="metricsSub"></p>
    <table id="metrics"></table>
  </section>

  <section class="card foot">
    <h2>Nasıl çalışıyor?</h2>
    <ul>
      <li><b>Fizik modeli:</b> hava tahminindeki ışınım → güneş açısı ve panel eğimi → sıcaklık ve kayıplar → kW.</li>
      <li><b>AI modeli:</b> fizik modelinin çıktısını ve hava tahminini girdi alan kantil gradient boosting; toz ve sıcaklık gibi sistematik hataları düzeltir, P10/P50/P90 verir.</li>
      <li><b>Hata ölçümü:</b> yalnızca gündüz saatleri; zamana göre ayrılmış test dönemi. Beceri skoru, naif modele (dün = yarın) göre RMSE azalmasıdır.</li>
    </ul>
  </section>
</div>
</div>
<script>
const R = __DATA__;
const css = n => getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(n).trim();
const fmt = (x, d = 0) => Number(x).toLocaleString('tr-TR', {maximumFractionDigits: d, minimumFractionDigits: d});
const A = R.advice;

document.getElementById('title').textContent = R.site;
const fd = new Date(R.forecast_day + 'T12:00:00');
document.getElementById('subtitle').textContent =
  `${R.backtest ? 'Geriye dönük test günü' : 'Tahmin günü'}: ${fd.toLocaleDateString('tr-TR', {day: 'numeric', month: 'long', year: 'numeric', weekday: 'long'})} · Kurulu güç ${fmt(R.kwp)} kWp`;
const banner = document.getElementById('demo');
if (R.source === 'demo') { banner.hidden = false;
  banner.textContent = 'Demo sürümü: veriler sentetiktir (Gaziantep iklimine benzetilmiş). Gerçek tesis verisi bağlandığında aynı panel gerçek değerleri gösterir.'; }
else if (R.backtest) { banner.hidden = false;
  banner.textContent = `Gerçek veri (${R.source}), geriye dönük test: model ${R.forecast_day} gününü hiç görmeden tahmin etti; gerçekleşen üretim grafikte. Tüketim varsayımsaldır (tesis gücüne ölçeklenmiş vardiya profili).`; }
if (R.backtest) { document.getElementById('tomorrowTitle').textContent = 'Tahmin günü: tahmin, gerçekleşen üretim ve tüketim, 15 dakikalık';
  document.getElementById('actualLegend').hidden = false; }

const icons = {
  EVET: ['--good', 'Yarın üretim var', '<path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>'],
  KISMEN: ['--warning', 'Yarın kısmi üretim', '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="2.4"/><path d="M12 4a8 8 0 0 1 0 16z" fill="currentColor"/>'],
  HAYIR: ['--critical', 'Yarın düşük üretim', '<path d="M7 7l10 10M17 7L7 17" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/>'],
};
const [tok, label, path] = icons[A.verdict];
const v = document.getElementById('verdict');
v.style.color = css(tok);
v.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${path}</svg><span style="color:var(--text-primary)">${A.verdict} · ${label}</span>`;
document.getElementById('msg').textContent = A.message;

const tiles = [
  ['Tahmini üretim', `${fmt(A.energy_kwh)} kWh`, `aralık ${fmt(A.energy_low)}–${fmt(A.energy_high)} kWh` + (R.backtest ? ` · gerçekleşen ${fmt(R.backtest_actual_kwh)} kWh` : '')],
  ['Güneşin karşıladığı tüketim', `%${fmt(A.solar_share_pct)}`, `günlük tüketim ${fmt(A.load_kwh)} kWh`],
  ['En verimli saatler', A.window ? `${A.window[0]}–${A.window[1]}` : '—', A.window ? `pencerede güneş payı %${fmt(A.window_share_pct)}` : 'belirgin pencere yok'],
  ['Tüketimi aşan üretim', `${fmt(A.surplus_kwh)} kWh`, 'saatlik mahsuplaşmada düşük değerli'],
];
document.getElementById('tiles').innerHTML = tiles.map(([l, val, n]) =>
  `<div class="card tile"><div class="label">${l}</div><div class="value">${val}</div><div class="note">${n}</div></div>`).join('');

const m = R.metrics, best = Math.max(...m.map(r => r.skill_pct));
document.getElementById('metricsSub').textContent =
  `Test: ${R.test_days} gün · Eğitim: ${R.train_days} gün · P10–P90 aralığının kapsama oranı %${fmt(R.coverage_p10_p90)} (hedef %80).`;
document.getElementById('metrics').innerHTML =
  '<tr><th>Model</th><th>MAE (kW)</th><th>RMSE (kW)</th><th>nRMSE (% kWp)</th><th>Beceri (%)</th></tr>' +
  m.map(r => `<tr class="${r.skill_pct === best ? 'best' : ''}"><td>${r.model}</td><td>${fmt(r.MAE_kW, 1)}</td><td>${fmt(r.RMSE_kW, 1)}</td><td>${fmt(r.nRMSE_pct, 1)}</td><td>${fmt(r.skill_pct, 0)}</td></tr>`).join('');

// Bağımlılıksız SVG çizgi grafiği: bant (P10–P90), çizgiler, gezinme ipucu.
const NS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; };
function niceMax(v) { if (v <= 0) return 1; const p = 10 ** Math.floor(Math.log10(v)), r = v / p;
  return (r <= 1 ? 1 : r <= 2 ? 2 : r <= 2.5 ? 2.5 : r <= 5 ? 5 : 10) * p; }

function lineChart(box, cfg) {
  const tip = document.createElement('div'); tip.className = 'tip'; box.appendChild(tip);
  function draw() {
    box.querySelectorAll('svg').forEach(s => s.remove());
    const W = box.clientWidth, H = box.clientHeight, m = {l: 52, r: 12, t: 26, b: 28};
    const pw = W - m.l - m.r, ph = H - m.t - m.b, n = cfg.labels.length;
    const all = cfg.series.flatMap(s => s.data).concat(cfg.band ? cfg.band.hi : []).filter(v => v != null);
    const yMax = niceMax(Math.max(...all) * 1.05);
    const X = i => m.l + (n > 1 ? i / (n - 1) : 0) * pw, Y = v => m.t + ph - (v / yMax) * ph;
    const svg = el('svg', {viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true'}, null); box.prepend(svg);
    for (let k = 0; k <= 4; k++) { const v = yMax * k / 4, y = Y(v);
      el('line', {x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: k ? css('--grid') : css('--axis'), 'stroke-width': 1}, svg);
      el('text', {x: m.l - 8, y: y + 4, 'text-anchor': 'end'}, svg).textContent = fmt(v); }
    el('text', {x: m.l - 8, y: 10, 'text-anchor': 'end'}, svg).textContent = 'kW';
    cfg.labels.forEach((l, i) => { const t = cfg.xTick(l, i); if (!t) return;
      el('line', {x1: X(i), x2: X(i), y1: m.t + ph, y2: m.t + ph + 4, stroke: css('--axis')}, svg);
      el('text', {x: X(i), y: H - 8, 'text-anchor': 'middle'}, svg).textContent = t; });
    if (cfg.band) { const {lo, hi} = cfg.band;
      const up = hi.map((v, i) => `${X(i)},${Y(v)}`), dn = lo.map((v, i) => `${X(i)},${Y(v)}`).reverse();
      el('polygon', {points: up.concat(dn).join(' '), fill: css(cfg.band.color), 'fill-opacity': 0.18}, svg); }
    for (const s of cfg.series) { let d = '', pen = false;
      s.data.forEach((v, i) => { if (v == null) { pen = false; return; } d += `${pen ? 'L' : 'M'}${X(i).toFixed(1)},${Y(v).toFixed(1)}`; pen = true; });
      el('path', {d, fill: 'none', stroke: css(s.color), 'stroke-width': s.width || 2, 'stroke-linejoin': 'round',
        'stroke-linecap': 'round', 'stroke-dasharray': s.dash || 'none'}, svg); }
    const cross = el('line', {y1: m.t, y2: m.t + ph, stroke: css('--axis'), 'stroke-width': 1, visibility: 'hidden'}, svg);
    const dots = cfg.series.map(s => el('circle', {r: 4.5, fill: css(s.color), stroke: css('--surface-1'), 'stroke-width': 2, visibility: 'hidden'}, svg));
    const hit = el('rect', {x: m.l, y: m.t, width: pw, height: ph, fill: 'transparent'}, svg);
    const move = ev => { const r = svg.getBoundingClientRect(), px = (ev.touches ? ev.touches[0].clientX : ev.clientX) - r.left;
      const i = Math.max(0, Math.min(n - 1, Math.round((px - m.l) / pw * (n - 1))));
      cross.setAttribute('x1', X(i)); cross.setAttribute('x2', X(i)); cross.setAttribute('visibility', 'visible');
      cfg.series.forEach((s, k) => { const v = s.data[i]; dots[k].setAttribute('visibility', v == null ? 'hidden' : 'visible');
        if (v != null) { dots[k].setAttribute('cx', X(i)); dots[k].setAttribute('cy', Y(v)); } });
      let h = `<b>${cfg.tipTitle(cfg.labels[i])}</b>`;
      cfg.series.forEach(s => { if (s.data[i] != null) h += `<div><i style="background:var(${s.color})"></i>${s.name}: ${fmt(s.data[i])} kW</div>`; });
      if (cfg.band) h += `<div style="color:var(--text-secondary)">Olası aralık: ${fmt(cfg.band.lo[i])}–${fmt(cfg.band.hi[i])} kW</div>`;
      tip.innerHTML = h; tip.style.display = 'block';
      const tx = X(i) + 14 + tip.offsetWidth > W ? X(i) - 14 - tip.offsetWidth : X(i) + 14;
      tip.style.left = tx + 'px'; tip.style.top = m.t + 4 + 'px'; };
    const leave = () => { tip.style.display = 'none'; cross.setAttribute('visibility', 'hidden'); dots.forEach(d => d.setAttribute('visibility', 'hidden')); };
    hit.addEventListener('mousemove', move); hit.addEventListener('touchstart', move, {passive: true});
    hit.addEventListener('touchmove', move, {passive: true}); hit.addEventListener('mouseleave', leave);
  }
  draw(); new ResizeObserver(() => draw()).observe(box);
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', draw);
}

const T = R.tomorrow;
lineChart(document.getElementById('cTomorrow'), {
  labels: T.time,
  band: {lo: T.p10, hi: T.p90, color: '--prod'},
  series: [
    {name: 'Tahmini üretim (P50)', data: T.p50, color: '--prod', width: 2.5},
    {name: 'Planlanan tüketim', data: T.load, color: '--load'},
  ].concat(T.actual ? [{name: 'Gerçekleşen üretim', data: T.actual, color: '--model', dash: '5 4'}] : []),
  xTick: t => t.endsWith(':00') && +t.slice(0, 2) % 3 === 0 ? t : '',
  tipTitle: t => (R.backtest ? '' : 'Yarın ') + t,
});
const Rc = R.recent;
const dayLabel = t => new Date(t.slice(0, 10) + 'T12:00:00').toLocaleDateString('tr-TR', {day: 'numeric', month: 'short', weekday: 'short'});
lineChart(document.getElementById('cRecent'), {
  labels: Rc.time,
  series: [
    {name: 'Gerçek üretim', data: Rc.actual, color: '--prod'},
    {name: 'AI tahmini (P50)', data: Rc.p50, color: '--model', dash: '5 4'},
    {name: 'Tüketim', data: Rc.load, color: '--load', width: 1.5},
  ],
  xTick: t => t.endsWith('12:00') ? dayLabel(t) : '',
  tipTitle: t => `${dayLabel(t)} ${t.slice(11)}`,
});
</script>
</body>
</html>
"""


def build_dashboard(result: dict, path="outputs/dashboard.html") -> Path:
    data = json.dumps(result, ensure_ascii=False).replace("</", "<\\/")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(TEMPLATE.replace("__DATA__", data), encoding="utf-8")
    return p
