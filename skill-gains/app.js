const D = window.DATA, $ = id => document.getElementById(id);
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); if (cls) e.className = cls; e.append(...kids.filter(k => k != null)); return e; };
const pts = x => { const g = Math.round(x.w - x.wo); return (g > 0 ? '+' : g < 0 ? '−' : '') + Math.abs(g); };
const pct = v => Math.round(v) + '%', mean = a => a.reduce((s, v) => s + v, 0) / a.length;
const name = s => `${s.model} in ${s.tool}`;
const ALL = 'All jobs';
let kind = ALL, setup = -1;

function bar(x) {
  const b = el('div', 'bar'), base = el('i', 'base'), end = el('i', x.w >= x.wo ? 'gain' : 'lost'), lo = Math.min(x.w, x.wo), hi = Math.max(x.w, x.wo);
  base.style.cssText = `left:0;width:${lo}%`;
  end.style.cssText = `left:calc(${lo}% + ${lo ? 2 : 0}px);width:max(0px,calc(${hi - lo}% - ${lo ? 2 : 0}px))`;
  b.append(base, end); b.setAttribute('aria-hidden', 'true'); return b;
}
function numbers(x) { return el('div', 'num', el('b', '', pts(x) + ' points'), el('small', '', `${pct(x.wo)} to ${pct(x.w)}`)); }

function columns() {
  const top = 72, list = [...D.kinds].sort((a, b) => (b.w - b.wo) - (a.w - a.wo));
  for (const k of list) {
    const add = el('i', 'add'), base = el('i', 'base'), lab = el('strong', '', pts(k)), t = el('div', 'tower', add, base, lab, el('span', '', pct(k.wo)));
    const a = k.wo / top * 100, b = (k.w - k.wo) / top * 100;
    base.style.cssText = `height:${a}%;--l:0%;--w:${a}%`;
    add.style.cssText = `bottom:calc(${a}% + 2px);height:${b}%;--l:calc(${a}% + 2px);--w:${b}%`;
    lab.style.cssText = `bottom:${a + b}%;--e:${a + b}%`;
    const c = el('button', 'col', t, el('em', '', k.kind)); c.type = 'button'; c.dataset.kind = k.kind;
    c.setAttribute('aria-label', `${k.kind}: ${pct(k.wo)} passed without a skill, ${pct(k.w)} with one`);
    c.onclick = () => { kind = k.kind; draw(); $('look').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); };
    $('columns').append(c);
  }
}
function group(title, rows) { return rows.length ? [el('h3', '', title), ...rows] : []; }

function models() {
  const rows = D.kindSetup.filter(x => x.kind === kind).map(x => ({ ...x, ...D.setups[x.s] })).sort((a, b) => (b.s === setup) - (a.s === setup) || a.model.localeCompare(b.model) || a.tool.localeCompare(b.tool));
  const row = x => { const r = el('div', 'row' + (x.s === setup ? ' on' : ''), el('div', 'who', el('b', '', x.model), el('small', '', `${x.tool}, ${x.n} ${x.n === 1 ? 'job' : 'jobs'}`)), bar(x), numbers(x)); return r; };
  const up = rows.filter(x => x.v > 0), open = rows.filter(x => !x.v), down = rows.filter(x => x.v < 0);
  $('mh').textContent = kind;
  const me = rows.find(x => x.s === setup), said = { 1: 'the skill clearly helps', 0: "we can't tell yet", '-1': 'the skill clearly makes it worse' };
  const mine = me ? `${name(me)}: ${said[me.v]}, ${pts(me)} points over ${me.n} ${me.n === 1 ? 'job' : 'jobs'}. ` : setup >= 0 ? `${name(D.setups[setup])} ran no jobs of this kind. ` : '';
  $('msum').textContent = mine + `A skill clearly helped ${up.length} of ${rows.length} setups here. A setup is a model with the tool it ran in. They are listed by name, because they did not all run the same jobs.`;
  $('models').replaceChildren(...group('Clearly helps', up.map(row)), ...group("Can't tell yet", open.map(row)), ...group('Clearly worse', down.map(row)));
}

function pips(a, cls) {
  const p = el('span', 'pips ' + cls); p.setAttribute('role', 'img');
  p.setAttribute('aria-label', (cls === 'p1' ? 'With skill: ' : 'Without skill: ') + a.map(v => v >= 1 ? 'passed' : v > 0 ? 'partly passed' : 'failed').join(', '));
  p.title = p.getAttribute('aria-label');
  for (const v of a) { const i = el('i'); i.style.setProperty('--f', v * 100 + '%'); p.append(i); }
  return p;
}
function more(t) {
  const runs = t.runs.filter(r => setup < 0 || r[0] === setup).map(r => ({ s: D.setups[r[0]], r })).sort((a, b) => name(a.s).localeCompare(name(b.s)));
  const box = el('div', 'more');
  if (t.leak) box.append(el('p', 'warn', 'The test needs a rule that only the skill mentions, so this gain is too high.'));
  box.append(el('p', '', (t.skills.length === 1 ? 'Skill: ' : 'Skills: ') + t.skills.join(', ')), el('p', '', 'Each circle is one run. Full means passed, empty means failed.'));
  const g = el('div', 'runs');
  for (const { s, r } of runs) g.append(el('div', 'run', el('span', '', s.model + ' ', el('small', '', s.tool)), pips(r[1], 'p0'), pips(r[2], 'p1')));
  box.append(el('ul', 'key', el('li', '', el('i', 'k base'), 'Without a skill'), el('li', '', el('i', 'k gain'), 'With a skill')), g);
  return box;
}
function jobs() {
  let list = D.tasks.filter(t => kind === ALL || t.kind === kind);
  if (setup >= 0) list = list.flatMap(t => { const r = t.runs.find(r => r[0] === setup); return r ? [{ ...t, wo: mean(r[1]) * 100, w: mean(r[2]) * 100, v: null }] : []; });
  list.sort((a, b) => (b.w - b.wo) - (a.w - a.wo) || a.about.localeCompare(b.about));
  const row = t => {
    const d = el('details', '', el('summary', 'row', el('div', 'about', el('b', '', t.about), el('small', '', (kind === ALL ? t.kind : t.id) + (t.leak ? ', gain too high' : ''))), bar(t), numbers(t)));
    d.addEventListener('toggle', () => { if (d.open && d.children.length === 1) d.append(more(t)); });
    return d;
  };
  if (setup < 0) {
    $('jsum').textContent = 'Average over all setups that ran the job, largest gain first. Open a job to see every single run.';
    $('jobs').replaceChildren(...group('Clearly helps', list.filter(t => t.v > 0).map(row)), ...group("Can't tell yet", list.filter(t => !t.v).map(row)), ...group('Clearly worse', list.filter(t => t.v < 0).map(row)));
  } else {
    $('jsum').textContent = `${name(D.setups[setup])}, largest gain first. One model has at most three runs with and three without per job. That is too few to say "clearly helps" for a single job.`;
    $('jobs').replaceChildren(...(list.length ? [el('div', 'none'), ...list.map(row)] : [el('p', 'none', 'This setup ran no jobs of this kind. Choose another kind or model.')]));
  }
}
function draw() {
  $('kind').value = kind; $('setup').value = setup;
  if (kind !== ALL) history.replaceState(null, '', '#' + encodeURIComponent(kind)); else if (location.hash) history.replaceState(null, '', location.pathname + location.search);
  for (const c of document.querySelectorAll('.col')) c.setAttribute('aria-pressed', c.dataset.kind === kind);
  models(); jobs();
}
function notes() {
  const n = v => v.toLocaleString('en'), c = D.cells, sum = c.up + c.same + c.down;
  const N = [
    ['How much was tested.', `${D.tasks.length} jobs, ${D.setups.length} setups and ${n(D.trials)} runs. Most jobs ran three times with a skill and three times without.`],
    ['Averages hide a lot.', `We compared each job on each setup, ${n(sum)} pairs. The skill side did better in ${n(c.up)}, the same in ${n(c.same)} and worse in ${n(c.down)}. Part of that is luck.`],
    ['What "clearly helps" means.', 'We shuffled the runs with and without a skill 20,000 times. "Clearly helps" means luck alone rarely gives such a gain. Up to about one in ten of these labels may still be luck.'],
    ['"Can\'t tell yet" is not "no effect".', 'It means there are too few runs, or the gain is too small to separate from luck.'],
    ['The skills had a head start.', 'Each one was picked for its job, and SkillsBench removed jobs where its skill made no visible difference. A skill you find yourself may help less.'],
    ['It does not say which skill is best.', 'Each job has one set of skills, so rival skills are not compared here.'],
    ['Models did not run the same jobs.', 'Do not rank them by these numbers. The same model can also do better or worse in another tool.'],
    ['Two batches of runs.', `In the later batch a run that ran out of time counts as failed. The earlier batch left such runs out: ${D.setups.filter(s => s.batch === 1).map(s => s.model).join(', ')}.`],
    ['Older models only.', 'The runs were published by June 2026. Newer models and Antigravity are not in them. Five setups with fewer than 40 jobs are left out.'],
  ];
  $('notes').append(...N.map(([a, b]) => el('p', '', el('b', '', a + ' '), b)));
}
for (const k of [ALL, ...D.kinds.map(k => k.kind)]) $('kind').append(new Option(k, k));
$('setup').append(new Option('All models', -1), ...D.setups.map((s, i) => [name(s), i]).sort((a, b) => a[0].localeCompare(b[0])).map(([t, i]) => new Option(t, i)));
$('kind').onchange = e => { kind = e.target.value; draw(); };
$('setup').onchange = e => { setup = +e.target.value; draw(); };
// A link such as gains/#Science opens that kind of job, and choosing one makes such a link.
function follow() {
  let want = ''; try { want = decodeURIComponent(location.hash.slice(1)); } catch { /* not one of ours */ }
  if (!D.kinds.some(k => k.kind === want)) return false;
  kind = want; draw(); $('look').scrollIntoView(); return true;
}
addEventListener('hashchange', follow);
columns(); notes(); if (!follow()) draw();
