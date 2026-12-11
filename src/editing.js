import './editing.css';
import * as THREE from 'three';

const $ = (s) => document.querySelector(s);
const base = import.meta.env.BASE_URL;
const url = (p) => base + p;

const state = {
  data: null,
  objectIndex: 0,
  levels: [0, 0, 0],
  materialIndex: 0,
  codeAxis: 'component',
  newView: null,
  frameKey: null,
  token: 0,
  ready: false,
};

const object = () => state.data.objects[state.objectIndex];
const numericRank = (axis) => (typeof axis.levels[0].value === 'number' ? 0 : 1);
const comboKey = (lv) => `c${lv[0]}-${lv[1]}-${lv[2]}`;
const rgb = (c) => `rgb(${c.slice(0, 3).map((v) => Math.round(v * 255)).join(',')})`;

function fmtValue(axis, level) {
  const v = level.value;
  if (typeof v === 'string') return `"${v}"`;
  if (typeof v === 'number' && !Number.isInteger(v)) return String(Number(v.toFixed(3)));
  return String(v);
}

const token = (axis, i) => `${axis.field} = ${fmtValue(axis, axis.levels[i])}`;

/* ---------------------------------------------------------------- viewers */

async function ensureViewers() {
  if (state.newView) return;
  const { AssetViewer } = await import('./viewer.js');
  state.newView = new AssetViewer($('#edit3d-new'));
}

/* Distance at which the whole shared bbox of the bucket fits the viewport. */
function fitDistance(v, center, f, dir, r) {
  const tanV = Math.tan((v.camera.fov * Math.PI) / 360);
  const tanH = tanV * (v.camera.aspect || 1);
  const worldUp = new THREE.Vector3(0, 1, 0);
  const right = new THREE.Vector3().crossVectors(worldUp, dir).normalize();
  const up = new THREE.Vector3().crossVectors(dir, right).normalize();
  const p = new THREE.Vector3();
  const margin = 1.12;
  let d = r * 2;
  for (const x of [f.min[0], f.max[0]]) {
    for (const y of [f.min[1], f.max[1]]) {
      for (const z of [f.min[2], f.max[2]]) {
        p.set(x, y, z).sub(center);
        const along = p.dot(dir);
        d = Math.max(
          d,
          along + (Math.abs(p.dot(right)) * margin) / tanH,
          along + (Math.abs(p.dot(up)) * margin) / tanV,
        );
      }
    }
  }
  return d;
}

/* Shared frame per (component, count): size changes then stay true to scale. */
function applyFrame(force = false) {
  const o = object();
  const key = `c${state.levels[0]}-${state.levels[1]}`;
  const f = o.frames[key];
  if (!f) return;
  if (!force && state.frameKey === key) return;
  state.frameKey = key;
  const center = new THREE.Vector3(...f.center);
  const r = Math.max(f.radius, 0.01);
  const dir = new THREE.Vector3(1.32, 0.86, 1.55).normalize();
  for (const v of [state.newView]) {
    v.camera.position.copy(center).addScaledVector(dir, fitDistance(v, center, f, dir, r));
    v.camera.near = r / 100;
    v.camera.far = r * 80;
    v.camera.updateProjectionMatrix();
    v.controls.target.copy(center);
    v.controls.minDistance = r * 0.6;
    v.controls.maxDistance = r * 14;
    v.controls.update();
  }
}

/* --------------------------------------------------------- runtime finish */

function applyMaterial() {
  const model = state.newView?.model;
  if (!model) return;
  const mat = object().materials[state.materialIndex];
  const rules = mat.rules || [];
  model.traverse((node) => {
    if (!node.isMesh) return;
    for (const m of [].concat(node.material || [])) {
      if (!m.userData.__orig) {
        m.userData.__orig = {
          color: m.color?.clone(),
          metalness: m.metalness,
          roughness: m.roughness,
        };
      }
      const o = m.userData.__orig;
      if (o.color && m.color) m.color.copy(o.color);
      if (typeof o.metalness === 'number') m.metalness = o.metalness;
      if (typeof o.roughness === 'number') m.roughness = o.roughness;
      for (const rule of rules) {
        if (!rule.prefixes.some((p) => (m.name || '').startsWith(p))) continue;
        m.color?.setRGB(rule.color[0], rule.color[1], rule.color[2]);
        m.metalness = rule.metallic;
        m.roughness = rule.roughness;
      }
    }
  });
}

/* -------------------------------------------------------------- rendering */

function renderObjects() {
  $('#edit3d-objects').innerHTML = state.data.objects
    .map((o, i) => `<button role="tab" aria-selected="${i === state.objectIndex}" data-i="${i}"><img src="${url(o.thumbnail)}" alt="${o.name}" loading="lazy"/><span>${o.name}</span></button>`)
    .join('');
  $('#edit3d-objects').querySelectorAll('button').forEach((b) => {
    b.addEventListener('click', () => selectObject(Number(b.dataset.i)));
  });
}

function knobRow({ kind, label, stops, value, ticks, active, slider }) {
  return `<div class="edit3d-row${active ? ' on' : ''}" data-kind="${kind}">`
    + `<div class="edit3d-knoblabel"><span class="edit3d-rowlabel">${label}</span></div>`
    + `<div class="edit3d-knobtrack">`
    + `<input class="edit3d-slider" type="range" ${slider} min="0" max="${stops - 1}" step="1" value="${value}" aria-label="${label}">`
    + `<div class="edit3d-ticks">${ticks}</div>`
    + `</div></div>`;
}

function renderControls() {
  const o = object();
  /* Numeric knobs first, categorical knobs after: like parameters sit together. */
  const rows = o.axes
    .map((axis, i) => ({ axis, i }))
    .sort((a, b) => numericRank(a.axis) - numericRank(b.axis))
    .map(({ axis, i }) => knobRow({
      kind: axis.kind,
      label: axis.label,
      stops: axis.levels.length,
      value: state.levels[i],
      active: state.codeAxis === axis.kind,
      slider: `data-slider="${i}"`,
      ticks: axis.levels
        .map((lv, j) => `<button type="button" data-axis="${i}" data-level="${j}" aria-pressed="${state.levels[i] === j}">${lv.label}</button>`)
        .join(''),
    }))
    .join('');
  const matRow = knobRow({
    kind: 'material',
    label: 'Material',
    stops: o.materials.length,
    value: state.materialIndex,
    active: state.codeAxis === 'material',
    slider: 'data-slider="mat"',
    ticks: o.materials
      .map((m, j) => `<button type="button" data-mat="${j}" aria-pressed="${state.materialIndex === j}"><i class="swatch" style="background:${rgb(m.swatch)}"></i>${m.label}</button>`)
      .join(''),
  });
  const host = $('#edit3d-controls');
  host.innerHTML = rows + matRow.replace('class="edit3d-row', 'class="edit3d-row edit3d-matrow');

  host.querySelectorAll('button[data-axis]').forEach((b) => {
    b.addEventListener('click', () => setLevel(Number(b.dataset.axis), Number(b.dataset.level)));
  });
  host.querySelectorAll('button[data-mat]').forEach((b) => {
    b.addEventListener('click', () => setMaterial(Number(b.dataset.mat)));
  });
  host.querySelectorAll('input[data-slider]').forEach((s) => {
    s.addEventListener('input', () => {
      const v = Number(s.value);
      if (s.dataset.slider === 'mat') setMaterial(v);
      else setLevel(Number(s.dataset.slider), v);
    });
  });
  syncControls();
}

/* Update the knobs in place so a slider drag is never interrupted by a re-render. */
function syncControls() {
  const o = object();
  const host = $('#edit3d-controls');
  if (!host) return;
  o.axes.forEach((axis, i) => {
    const row = host.querySelector(`.edit3d-row[data-kind="${axis.kind}"]`);
    if (!row) return;
    row.classList.toggle('on', state.codeAxis === axis.kind);
    const slider = row.querySelector('input[data-slider]');
    slider.value = String(state.levels[i]);
    slider.setAttribute('aria-valuetext', `${axis.label} = ${axis.levels[state.levels[i]].label}`);
    row.querySelectorAll('button[data-axis]').forEach((b) => {
      b.setAttribute('aria-pressed', String(Number(b.dataset.level) === state.levels[i]));
    });
  });
  const matRow = host.querySelector('.edit3d-matrow');
  if (matRow) {
    matRow.classList.toggle('on', state.codeAxis === 'material');
    const slider = matRow.querySelector('input[data-slider]');
    slider.value = String(state.materialIndex);
    slider.setAttribute('aria-valuetext', `Material = ${o.materials[state.materialIndex].label}`);
    matRow.querySelectorAll('button[data-mat]').forEach((b) => {
      b.setAttribute('aria-pressed', String(Number(b.dataset.mat) === state.materialIndex));
    });
  }
}

function renderCaptions() {
  const o = object();
  const [comp, cnt, size] = o.axes;
  const after = [
    `${comp.levels[state.levels[0]].label}`,
    `${cnt.levels[state.levels[1]].label}${cnt.unit ? ' ' + cnt.unit : ''}`,
    `${size.levels[state.levels[2]].label}`,
    o.materials[state.materialIndex].label,
  ].join(' · ');
  $('#edit3d-new-cap').textContent = after;
  const g = o.geometry[comboKey(state.levels)];
  const tris = g.triangles ? `${Math.round(g.triangles).toLocaleString()} tris` : '';
  const mb = `${(g.bytes / 1e6).toFixed(2)} MB`;
  $('#edit3d-meta').textContent = `${o.name} · ${comboKey(state.levels)} · ${[tris, mb].filter(Boolean).join(' · ')} · precompiled generator run, meshopt`;
}

function renderCode() {
  const o = object();
  let payload;
  if (state.codeAxis === 'material') {
    payload = materialCode();
  } else {
    const index = o.axes.findIndex((a) => a.kind === state.codeAxis);
    const axis = o.axes[index];
    const snippet = o.sources[state.codeAxis].levels[state.levels[index]];
    payload = {
      file: o.sources[state.codeAxis].file,
      lines: snippet.lines,
      highlight: snippet.highlight,
      url: snippet.url,
      tag: token(axis, state.levels[index]),
      header: `L${snippet.start}–L${snippet.end}`,
    };
  }
  $('#edit3d-codefile').textContent = payload.file;
  $('#edit3d-codelines').textContent = payload.header;
  const body = $('#edit3d-codebody');
  body.innerHTML = payload.lines
    .map((row) => {
      const n = row.n == null ? '' : row.n;
      const hl = row.n != null && payload.highlight.includes(row.n) ? ' hl' : '';
      return `<div class="cl${hl}"><span class="cln">${n}</span><span class="clt">${escapeHtml(row.t)}</span></div>`;
    })
    .join('');
  const first = body.querySelector('.cl.hl');
  if (first) body.scrollTop = Math.max(0, first.offsetTop - body.clientHeight / 2);
  else body.scrollTop = 0;
  const link = $('#edit3d-codelink');
  link.href = payload.url || '#';
  link.hidden = !payload.url;
  $('#edit3d-codetag').textContent = payload.tag;
}

function materialCode() {
  const mat = object().materials[state.materialIndex];
  const tag = `material = "${mat.id}"`;
  if (!mat.rules) {
    return {
      file: 'runtime material swap (js)',
      header: 'as built',
      tag,
      url: null,
      lines: [
        { n: null, t: '// generated GLB keeps its baked materials' },
        { n: null, t: '// no runtime override for this material' },
      ],
      highlight: [],
    };
  }
  const r = mat.rules[0];
  const lines = [
    "// runtime material - geometry is untouched",
    `const prefixes = [${r.prefixes.map((p) => `'${p}'`).join(', ')}];`,
    'after.traverse((node) => {',
    '  if (!node.isMesh) return;',
    '  for (const m of [].concat(node.material)) {',
    '    if (!prefixes.some((p) => m.name.startsWith(p))) continue;',
    `    m.color.setRGB(${r.color.slice(0, 3).map((v) => v.toFixed(2)).join(', ')});`,
    `    m.metalness = ${r.metallic.toFixed(2)};`,
    `    m.roughness = ${r.roughness.toFixed(2)};`,
    '  }',
    '});',
  ];
  const numbered = lines.map((t, i) => ({ n: i + 1, t }));
  const highlight = [7, 8, 9];
  return { file: 'runtime material swap (js)', header: 'PBR override', tag, url: null, lines: numbered, highlight };
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

/* ----------------------------------------------------------------- loading */

async function loadAfter() {
  const o = object();
  const g = o.geometry[comboKey(state.levels)];
  const tokenId = ++state.token;
  const stage = $('#edit3d-new').closest('.edit3d-stage');
  stage.classList.add('is-busy');
  try {
    const ok = await state.newView.load(url(g.url), { recenter: false, autoFrame: false, zUp: true });
    if (!ok || tokenId !== state.token) return;
    applyFrame();
    applyMaterial();
    renderCaptions();
  } finally {
    if (tokenId === state.token) stage.classList.remove('is-busy');
  }
}

async function loadObject() {
  const o = object();
  state.levels = o.axes.map((a) => a.default);
  state.materialIndex = 0;
  state.frameKey = null;
  state.codeAxis = 'component';
  renderControls();
  renderCaptions();
  renderCode();
  const tokenId = ++state.token;
  if (tokenId !== state.token) return;
  await loadAfter();
}

function setLevel(axisIndex, levelIndex) {
  if (state.levels[axisIndex] === levelIndex) {
    state.codeAxis = object().axes[axisIndex].kind;
    syncControls();
    renderCode();
    return;
  }
  state.levels[axisIndex] = levelIndex;
  state.codeAxis = object().axes[axisIndex].kind;
  syncControls();
  renderCode();
  renderCaptions();
  loadAfter();
}

function setMaterial(index) {
  if (state.materialIndex === index) {
    state.codeAxis = 'material';
    syncControls();
    renderCode();
    return;
  }
  state.materialIndex = index;
  state.codeAxis = 'material';
  syncControls();
  renderCode();
  applyMaterial();
  renderCaptions();
}

function selectObject(i) {
  if (i === state.objectIndex && state.ready) return;
  state.objectIndex = i;
  renderObjects();
  loadObject();
}

async function boot() {
  const section = $('#editing');
  if (!section) return;
  state.data = await fetch(url('data/editing.json')).then((r) => r.json());
  renderObjects();
  new IntersectionObserver(async ([e], obs) => {
    if (!e.isIntersecting) return;
    obs.disconnect();
    await ensureViewers();
    state.ready = true;
    await loadObject();
    window.rfwEditing = state;
    window.__editingReady = true;
  }, { rootMargin: '600px' }).observe(section);
}

boot();
