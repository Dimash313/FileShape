(() => {
'use strict';

/* ---------- Данные ---------- */
const SAVE_KEY = 'gran_save_v1';
const PRICE_GROWTH = 1.15;

const FORMS = [
  { n: 3,  name: 'Треугольник',        at: 0 },
  { n: 4,  name: 'Квадрат',            at: 100 },
  { n: 5,  name: 'Пятиугольник',       at: 1e3 },
  { n: 6,  name: 'Шестиугольник',      at: 1e4 },
  { n: 7,  name: 'Семиугольник',       at: 1e5 },
  { n: 8,  name: 'Восьмиугольник',     at: 1e6 },
  { n: 9,  name: 'Девятиугольник',     at: 1e7 },
  { n: 10, name: 'Десятиугольник',     at: 1e8 },
  { n: 12, name: 'Двенадцатиугольник', at: 1e9 },
  { n: 16, name: 'Шестнадцатиугольник',at: 1e10 },
  { n: 24, name: 'Почти круг',         at: 1e11 },
  { n: 48, name: 'Идеальная фигура',   at: 1e13 },
];

const GENS = [
  { id: 'dot',   name: 'Точка',       desc: 'Начало всего',               base: 15,    rate: 0.1,  ico: 'dot' },
  { id: 'line',  name: 'Отрезок',     desc: 'Две точки и путь между ними',base: 100,   rate: 1,    ico: 'line' },
  { id: 'tri',   name: 'Треугольник', desc: 'Самая прочная фигура',        base: 1100,  rate: 8,    ico: 'tri' },
  { id: 'sq',    name: 'Квадрат',     desc: 'Порядок и ровные углы',       base: 12e3,  rate: 47,   ico: 'sq' },
  { id: 'cube',  name: 'Куб',         desc: 'Третье измерение',            base: 130e3, rate: 260,  ico: 'cube' },
  { id: 'tess',  name: 'Тессеракт',   desc: 'Куб внутри куба',             base: 1.4e6, rate: 1400, ico: 'tess' },
  { id: 'frac',  name: 'Фрактал',     desc: 'Бесконечная вложенность',     base: 20e6,  rate: 7800, ico: 'frac' },
  { id: 'lattice',name:'Решётка',     desc: 'Целый кристалл',              base: 330e6, rate: 44e3, ico: 'lattice' },
];

// Разовые усиления
const UPS = [
  { id: 'tap1', name: 'Острый край',      desc: 'Нажатие ×2',                   price: 100,    show: s => s.total >= 50,    tapMult: 2 },
  { id: 'tap2', name: 'Алмазная грань',   desc: 'Нажатие ×2',                   price: 5e3,    show: s => s.total >= 2e3,   tapMult: 2 },
  { id: 'res',  name: 'Резонанс',         desc: 'Нажатие даёт ещё 3% от дохода в секунду', price: 2e4, show: s => s.total >= 8e3, resonance: 0.03 },
  { id: 'sym',  name: 'Симметрия',        desc: 'Все генераторы ×2',            price: 5e4,    show: s => s.total >= 2e4,   genMult: 2 },
  { id: 'tap3', name: 'Идеальный разрез', desc: 'Нажатие ×3',                   price: 2.5e5,  show: s => s.total >= 1e5,   tapMult: 3 },
  { id: 'gold', name: 'Золотое сечение',  desc: 'Все генераторы ×1,618',        price: 2e6,    show: s => s.total >= 8e5,   genMult: 1.618 },
  { id: 'res2', name: 'Эхо',              desc: 'Нажатие даёт ещё 5% от дохода в секунду', price: 1e7, show: s => s.total >= 4e6, resonance: 0.05 },
  { id: 'euler',name: 'Формула Эйлера',   desc: 'Все генераторы ×2',            price: 5e7,    show: s => s.total >= 2e7,   genMult: 2 },
  { id: 'tap4', name: 'Грань света',      desc: 'Нажатие ×5',                   price: 5e8,    show: s => s.total >= 2e8,   tapMult: 5 },
  { id: 'cryst',name: 'Кристаллизация',   desc: 'Все генераторы ×3',            price: 5e9,    show: s => s.total >= 2e9,   genMult: 3 },
];
// Усиления для каждого генератора: ×2 при 10 и 25 штуках
GENS.forEach(g => {
  UPS.push({ id: g.id + '_a', name: g.name + ': плотность', desc: g.name + ' ×2', price: g.base * 40,
    show: s => (s.gens[g.id] || 0) >= 10, gen: g.id, mult: 2, ico: g.ico });
  UPS.push({ id: g.id + '_b', name: g.name + ': точность', desc: g.name + ' ×2', price: g.base * 1500,
    show: s => (s.gens[g.id] || 0) >= 25, gen: g.id, mult: 2, ico: g.ico });
});

/* ---------- Состояние ---------- */
const fresh = () => ({
  cash: 0, total: 0, taps: 0, tapLvl: 0,
  gens: {}, ups: {},
  started: Date.now(), lastSave: Date.now(), playMs: 0,
  bestCombo: 0,
  settings: { vibrate: true, particles: true },
});
let S = load();

function load() {
  try {
    const raw = localStorage.getItem(SAVE_KEY);
    if (!raw) return fresh();
    const d = JSON.parse(raw);
    const s = Object.assign(fresh(), d);
    s.settings = Object.assign(fresh().settings, d.settings || {});
    ['cash','total','taps','tapLvl','playMs','bestCombo'].forEach(k => { if (!isFinite(s[k]) || s[k] < 0) s[k] = 0; });
    return s;
  } catch (e) { return fresh(); }
}
function save() {
  S.lastSave = Date.now();
  try { localStorage.setItem(SAVE_KEY, JSON.stringify(S)); } catch (e) {}
}

/* ---------- Расчёты ---------- */
const owned = id => S.gens[id] || 0;
function formIndex() { let i = 0; FORMS.forEach((f, k) => { if (S.total >= f.at) i = k; }); return i; }
const formMult = () => 1 + 0.1 * formIndex();
function genMultGlobal() { let m = 1; UPS.forEach(u => { if (S.ups[u.id] && u.genMult) m *= u.genMult; }); return m; }
function genMult(id) { let m = 1; UPS.forEach(u => { if (S.ups[u.id] && u.gen === id) m *= u.mult; }); return m; }
function genRate(g) { return g.rate * genMult(g.id) * genMultGlobal() * formMult(); }
function perSec() { return GENS.reduce((a, g) => a + owned(g.id) * genRate(g), 0); }
function tapMult() { let m = 1; UPS.forEach(u => { if (S.ups[u.id] && u.tapMult) m *= u.tapMult; }); return m; }
function resonance() { let r = 0; UPS.forEach(u => { if (S.ups[u.id] && u.resonance) r += u.resonance; }); return r; }
function tapLvlBonus() { // удвоение каждые 25 уровней
  return Math.pow(2, Math.floor(S.tapLvl / 25));
}
function baseTap() { return ((1 + S.tapLvl) * tapLvlBonus() * tapMult() + perSec() * resonance()) * formMult(); }
const tapLvlPrice = () => Math.ceil(20 * Math.pow(1.45, S.tapLvl));

function genPrice(g, n0 = owned(g.id)) { return g.base * Math.pow(PRICE_GROWTH, n0); }
function costFor(g, k) { const p = genPrice(g); return p * (Math.pow(PRICE_GROWTH, k) - 1) / (PRICE_GROWTH - 1); }
function maxAffordable(g) {
  const p = genPrice(g);
  if (S.cash < p) return 0;
  return Math.max(0, Math.floor(Math.log(S.cash * (PRICE_GROWTH - 1) / p + 1) / Math.log(PRICE_GROWTH)));
}

/* ---------- Форматирование ---------- */
const SUF = ['', ' тыс.', ' млн', ' млрд', ' трлн', ' квдрлн', ' квнтлн', ' скстлн', ' сптлн', ' октлн', ' нонлн', ' дцлн'];
function fmt(n, dec) {
  if (!isFinite(n)) return '∞';
  if (n < 1000) {
    if (dec && n < 100 && n % 1 !== 0) return n.toFixed(1).replace('.', ',');
    return String(Math.floor(n));
  }
  const e = Math.floor(Math.log10(n) / 3);
  if (e >= SUF.length) return n.toExponential(2).replace('.', ',');
  const v = n / Math.pow(1000, e);
  const s = v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2);
  return s.replace('.', ',') + SUF[e];
}
function fmtTime(ms) {
  const m = Math.floor(ms / 60000), h = Math.floor(m / 60);
  return h ? `${h} ч ${m % 60} мин` : `${m} мин`;
}

/* ---------- Иконки ---------- */
function icon(kind) {
  const st = 'fill="none" stroke="url(#ig)" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"';
  const defs = '<defs><linearGradient id="ig" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5eead4"/><stop offset="1" stop-color="#818cf8"/></linearGradient></defs>';
  const body = {
    dot: '<circle cx="15" cy="15" r="4.5" fill="#5eead4"/>',
    line: `<line x1="6" y1="24" x2="24" y2="6" ${st}/><circle cx="6" cy="24" r="2.5" fill="#5eead4"/><circle cx="24" cy="6" r="2.5" fill="#818cf8"/>`,
    tri: `<polygon points="15,4 26,24 4,24" ${st}/>`,
    sq: `<rect x="6" y="6" width="18" height="18" rx="1.5" ${st}/>`,
    cube: `<polygon points="15,3 26,9 26,21 15,27 4,21 4,9" ${st}/><polyline points="4,9 15,15 26,9" ${st}/><line x1="15" y1="15" x2="15" y2="27" ${st}/>`,
    tess: `<rect x="4" y="4" width="22" height="22" ${st}/><rect x="10" y="10" width="10" height="10" ${st}/><path d="M4 4l6 6M26 4l-6 6M4 26l6-6M26 26l-6-6" ${st}/>`,
    frac: `<polygon points="15,3 27,25 3,25" ${st}/><polygon points="15,25 9,14 21,14" ${st}/>`,
    lattice: `<path d="M5 5h20v20H5zM15 5v20M5 15h20" ${st}/><circle cx="15" cy="15" r="2.5" fill="#5eead4"/>`,
    tap: `<path d="M15 4v10M10 9l5 5 5-5" ${st}/><polygon points="15,17 24,26 6,26" ${st}/>`,
    star: `<polygon points="15,3 18.5,11.5 27,12 20.5,18 22.5,27 15,22.5 7.5,27 9.5,18 3,12 11.5,11.5" ${st}/>`,
  }[kind] || '';
  return `<svg viewBox="0 0 30 30">${defs}${body}</svg>`;
}

/* ---------- DOM ---------- */
const $ = id => document.getElementById(id);
const el = { count: $('count'), perSec: $('perSec'), perTap: $('perTap'), gens: $('gens'), ups: $('ups'),
  stats: $('stats'), btn: $('shapeBtn'), outer: $('outer'), inner: $('inner'), spokes: $('spokes'), spin: $('spin'),
  formName: $('formName'), formBar: $('formBar'), formNext: $('formNext'), toast: $('toast') };
let buyMode = '1';

// Генераторы: строим один раз
const genEls = {};
GENS.forEach(g => {
  const b = document.createElement('button');
  b.className = 'item';
  b.innerHTML = `<div class="ico">${icon(g.ico)}</div>
    <div class="info"><div class="name">${g.name}</div><div class="desc" data-r></div></div>
    <div class="side"><div class="owned" data-o>0</div><div class="price" data-p></div></div>`;
  b.addEventListener('click', () => buyGen(g));
  el.gens.appendChild(b);
  genEls[g.id] = { b, r: b.querySelector('[data-r]'), o: b.querySelector('[data-o]'), p: b.querySelector('[data-p]') };
});

function buyGen(g) {
  let k = buyMode === 'max' ? maxAffordable(g) : +buyMode;
  if (k < 1) return;
  const c = costFor(g, k);
  if (c > S.cash + 1e-9) { if (buyMode !== '1') { k = maxAffordable(g); if (k < 1) return; } else return; }
  const cost = costFor(g, k);
  S.cash -= cost; S.gens[g.id] = owned(g.id) + k;
  buzz(15); render(true);
}

let upsKey = '';
function buildUps() {
  const vis = UPS.filter(u => !S.ups[u.id] && u.show(S)).sort((a, b) => a.price - b.price);
  const key = 'L' + S.tapLvl + '|' + vis.map(u => u.id).join(',');
  if (key === upsKey) return;
  upsKey = key;
  el.ups.innerHTML = '';
  // Повторяемое: сила нажатия
  const t = document.createElement('button');
  t.className = 'item'; t.dataset.price = tapLvlPrice();
  t.innerHTML = `<div class="ico">${icon('tap')}</div>
    <div class="info"><div class="name">Сила нажатия</div><div class="desc">+1 к нажатию, каждые 25 уровней ×2</div></div>
    <div class="side"><div class="owned">${S.tapLvl}</div><div class="price">${fmt(tapLvlPrice())}</div></div>`;
  t.addEventListener('click', () => {
    const p = tapLvlPrice(); if (S.cash < p) return;
    S.cash -= p; S.tapLvl++; buzz(15); render(true);
  });
  el.ups.appendChild(t);
  vis.forEach(u => {
    const b = document.createElement('button');
    b.className = 'item'; b.dataset.price = u.price;
    b.innerHTML = `<div class="ico">${icon(u.ico || 'star')}</div>
      <div class="info"><div class="name">${u.name}</div><div class="desc">${u.desc}</div></div>
      <div class="side"><div class="price">${fmt(u.price)}</div></div>`;
    b.addEventListener('click', () => {
      if (S.cash < u.price || S.ups[u.id]) return;
      S.cash -= u.price; S.ups[u.id] = true; buzz([20, 40, 20]);
      toast('Куплено: ' + u.name); render(true);
    });
    el.ups.appendChild(b);
  });
  if (!vis.length) {
    const p = document.createElement('div');
    p.className = 'desc'; p.style.textAlign = 'center'; p.style.padding = '10px';
    p.textContent = 'Новые усиления откроются, когда соберёшь больше граней.';
    el.ups.appendChild(p);
  }
}

/* ---------- Фигура ---------- */
let curSides = 0;
function poly(n, r, rot) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = rot + i * 2 * Math.PI / n;
    pts.push([Math.cos(a) * r, Math.sin(a) * r]);
  }
  return pts;
}
function drawShape(n) {
  if (n === curSides) return;
  curSides = n;
  const rot = -Math.PI / 2;
  const o = poly(n, 92, rot), i = poly(n, 52, rot + Math.PI / n);
  el.outer.setAttribute('points', o.map(p => p.join(',')).join(' '));
  el.inner.setAttribute('points', i.map(p => p.join(',')).join(' '));
  el.spokes.innerHTML = n <= 16 ? o.map((p, k) => {
    const q = i[k];
    return `<line x1="${q[0].toFixed(1)}" y1="${q[1].toFixed(1)}" x2="${p[0].toFixed(1)}" y2="${p[1].toFixed(1)}"/>`;
  }).join('') : '';
}

/* ---------- Нажатия ---------- */
let combo = 0, lastTap = 0;
const comboMult = () => 1 + Math.min(combo, 50) / 50;

function tap(x, y) {
  const now = performance.now();
  combo = (now - lastTap < 450) ? combo + 1 : Math.max(0, combo - 3);
  lastTap = now;
  if (combo > S.bestCombo) S.bestCombo = combo;
  const gain = baseTap() * comboMult();
  S.cash += gain; S.total += gain; S.taps++;
  spinVel += 0.9;
  el.btn.classList.add('pop');
  clearTimeout(tap.t); tap.t = setTimeout(() => el.btn.classList.remove('pop'), 80);
  floatText(x, y, '+' + fmt(gain, true), combo >= 50);
  if (S.settings.particles) burst(x, y, 10);
  buzz(8);
}
el.btn.addEventListener('pointerdown', e => { e.preventDefault(); tap(e.clientX, e.clientY); });
el.btn.addEventListener('keydown', e => {
  if (e.key === ' ' || e.key === 'Enter') {
    e.preventDefault();
    const r = el.btn.getBoundingClientRect();
    tap(r.left + r.width / 2, r.top + r.height / 2);
  }
});
el.btn.addEventListener('contextmenu', e => e.preventDefault());

function floatText(x, y, txt, crit) {
  const d = document.createElement('div');
  d.className = 'float' + (crit ? ' crit' : '');
  d.textContent = txt;
  d.style.left = (x + (Math.random() * 30 - 15)) + 'px';
  d.style.top = y + 'px';
  document.body.appendChild(d);
  setTimeout(() => d.remove(), 900);
}

function buzz(p) { if (S.settings.vibrate && navigator.vibrate) { try { navigator.vibrate(p); } catch (e) {} } }

/* ---------- Частицы ---------- */
const cv = $('fx'), cx = cv.getContext('2d');
let parts = [], dpr = 1;
function resize() {
  dpr = Math.min(window.devicePixelRatio || 1, 2);
  cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
  cx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
addEventListener('resize', resize); resize();
const COLORS = ['#5eead4', '#818cf8', '#a5b4fc', '#99f6e4', '#e0e7ff'];
function burst(x, y, n) {
  for (let i = 0; i < n; i++) {
    const a = Math.random() * Math.PI * 2, sp = 2 + Math.random() * 5;
    parts.push({ x, y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp - 2, life: 1,
      rot: Math.random() * 6, vr: (Math.random() - .5) * .4, s: 4 + Math.random() * 6,
      sides: 3 + (Math.random() * 3 | 0), c: COLORS[Math.random() * COLORS.length | 0] });
  }
  if (parts.length > 350) parts.splice(0, parts.length - 350);
}
function drawParts(dt) {
  cx.clearRect(0, 0, innerWidth, innerHeight);
  const k = dt / 16.67;
  for (let i = parts.length - 1; i >= 0; i--) {
    const p = parts[i];
    p.vy += 0.22 * k; p.x += p.vx * k; p.y += p.vy * k; p.rot += p.vr * k; p.life -= 0.022 * k;
    if (p.life <= 0) { parts.splice(i, 1); continue; }
    cx.globalAlpha = p.life; cx.fillStyle = p.c;
    cx.beginPath();
    for (let j = 0; j < p.sides; j++) {
      const a = p.rot + j * 2 * Math.PI / p.sides;
      const px = p.x + Math.cos(a) * p.s, py = p.y + Math.sin(a) * p.s;
      j ? cx.lineTo(px, py) : cx.moveTo(px, py);
    }
    cx.closePath(); cx.fill();
  }
  cx.globalAlpha = 1;
}

/* ---------- Отрисовка интерфейса ---------- */
let lastForm = formIndex();
function render(force) {
  el.count.textContent = fmt(S.cash);
  el.perSec.textContent = fmt(perSec(), true);
  el.perTap.textContent = fmt(baseTap() * comboMult(), true) + (combo > 1 ? ` (комбо ×${comboMult().toFixed(2).replace('.', ',')})` : '');

  const fi = formIndex(), f = FORMS[fi], nx = FORMS[fi + 1];
  drawShape(f.n);
  el.formName.textContent = f.name;
  if (nx) {
    const prog = Math.min(1, (S.total - f.at) / (nx.at - f.at));
    el.formBar.style.width = (prog * 100).toFixed(1) + '%';
    el.formNext.textContent = `Следующая форма: ${nx.name} (${fmt(nx.at)} граней всего). Каждая форма даёт +10% ко всему.`;
  } else { el.formBar.style.width = '100%'; el.formNext.textContent = 'Все формы собраны.'; }
  if (fi > lastForm) {
    lastForm = fi; toast('Новая форма: ' + f.name + '! Доход +10%'); buzz([30, 50, 30]);
    const r = el.btn.getBoundingClientRect();
    if (S.settings.particles) burst(r.left + r.width / 2, r.top + r.height / 2, 40);
  }

  GENS.forEach((g, i) => {
    const e = genEls[g.id];
    const prevOwned = i === 0 || owned(GENS[i - 1].id) > 0 || owned(g.id) > 0;
    const k = buyMode === 'max' ? Math.max(1, maxAffordable(g)) : +buyMode;
    const c = costFor(g, k);
    e.b.classList.toggle('locked', !prevOwned && S.total < g.base * 0.5);
    e.b.classList.toggle('off', c > S.cash);
    e.o.textContent = owned(g.id);
    e.p.textContent = (k > 1 ? `×${k} · ` : '') + fmt(c);
    e.r.textContent = `${g.desc} · ${fmt(genRate(g), true)}/с за штуку`;
  });

  buildUps();
  el.ups.querySelectorAll('.item').forEach(b => b.classList.toggle('off', +b.dataset.price > S.cash));

  if (force || activeTab === 'stats') renderStats();
}
function renderStats() {
  const rows = [
    ['Граней сейчас', fmt(S.cash)],
    ['Собрано всего', fmt(S.total)],
    ['Нажатий', fmt(S.taps)],
    ['Лучшее комбо', S.bestCombo],
    ['Генераторов', GENS.reduce((a, g) => a + owned(g.id), 0)],
    ['Усилений куплено', Object.keys(S.ups).length],
    ['Форма', FORMS[formIndex()].name],
    ['Время в игре', fmtTime(S.playMs)],
  ];
  el.stats.innerHTML = rows.map(([a, b]) => `<div class="stat"><span>${a}</span><b>${b}</b></div>`).join('');
}

/* ---------- Вкладки и режимы ---------- */
let activeTab = 'gens';
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {
  activeTab = t.dataset.tab;
  document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x === t));
  document.querySelectorAll('.tab-body').forEach(x => x.classList.toggle('active', x.id === 'tab-' + activeTab));
  render(true);
}));
document.querySelectorAll('.mode').forEach(m => m.addEventListener('click', () => {
  buyMode = m.dataset.mode;
  document.querySelectorAll('.mode').forEach(x => x.classList.toggle('active', x === m));
  render(true);
}));

/* ---------- Тост и окна ---------- */
function toast(msg) {
  el.toast.textContent = msg; el.toast.classList.add('show');
  clearTimeout(toast.t); toast.t = setTimeout(() => el.toast.classList.remove('show'), 2600);
}
function modal({ title, text, body = '', ok = 'Да', cancel = 'Отмена', danger = false, onOk }) {
  const m = $('modal');
  $('modalTitle').textContent = title; $('modalText').textContent = text; $('modalBody').innerHTML = body;
  const okB = $('modalOk'), cB = $('modalCancel');
  okB.textContent = ok; cB.textContent = cancel; cB.style.display = cancel ? '' : 'none';
  okB.classList.toggle('danger-ok', danger);
  m.classList.remove('hidden');
  okB.onclick = () => { m.classList.add('hidden'); onOk && onOk(); };
  cB.onclick = () => m.classList.add('hidden');
}
$('resetBtn').addEventListener('click', () => modal({
  title: 'Сбросить прогресс?', text: 'Все грани, генераторы и усиления пропадут. Это нельзя отменить.',
  ok: 'Сбросить', danger: true,
  onOk: () => { localStorage.removeItem(SAVE_KEY); S = fresh(); lastForm = 0; curSides = 0; upsKey = ''; combo = 0; save(); render(true); toast('Прогресс сброшен'); }
}));
$('settingsBtn').addEventListener('click', () => {
  const sw = (k, label) => `<div class="toggle"><span>${label}</span><button class="switch ${S.settings[k] ? 'on' : ''}" data-k="${k}" aria-label="${label}"></button></div>`;
  modal({ title: 'Настройки', text: 'Прогресс сохраняется на этом устройстве автоматически.',
    body: sw('vibrate', 'Вибрация') + sw('particles', 'Частицы'), ok: 'Готово', cancel: '' });
  $('modalBody').querySelectorAll('.switch').forEach(s => s.addEventListener('click', () => {
    const k = s.dataset.k; S.settings[k] = !S.settings[k]; s.classList.toggle('on', S.settings[k]); save();
  }));
});

/* ---------- Игровой цикл ---------- */
let last = performance.now(), uiAcc = 0, saveAcc = 0, spinAng = 0, spinVel = 0;
function loop(now) {
  const dt = Math.min(now - last, 250); last = now;
  const sec = dt / 1000;
  const inc = perSec() * sec;
  S.cash += inc; S.total += inc; S.playMs += dt;
  if (now - lastTap > 600 && combo > 0) combo = Math.max(0, combo - sec * 25);

  spinVel *= Math.pow(0.92, dt / 16.67);
  spinAng = (spinAng + (0.06 + spinVel) * dt / 16.67) % 360;
  el.spin.setAttribute('transform', `rotate(${spinAng.toFixed(2)})`);
  drawParts(dt);

  uiAcc += dt; saveAcc += dt;
  if (uiAcc > 100) { uiAcc = 0; render(); }
  if (saveAcc > 5000) { saveAcc = 0; save(); }
  requestAnimationFrame(loop);
}

// Доход за время отсутствия: половина от дохода в секунду, максимум за 3 часа
(function offline() {
  const away = (Date.now() - (S.lastSave || Date.now())) / 1000;
  if (away > 30) {
    const gain = perSec() * Math.min(away, 3 * 3600) * 0.5;
    if (gain >= 1) {
      S.cash += gain; S.total += gain;
      setTimeout(() => toast('Пока тебя не было: +' + fmt(gain) + ' граней'), 400);
    }
  }
})();

document.addEventListener('visibilitychange', () => { if (document.hidden) save(); else last = performance.now(); });
addEventListener('pagehide', save);

lastForm = formIndex();
render(true);
requestAnimationFrame(loop);
})();
