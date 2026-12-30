// The app's window. mind.py decides what happens next; this shows it. Text from people, Qwen and GitHub only goes through textContent.
// A key goes from its field to the app and never comes back.
const $ = (s) => document.querySelector(s), main = $('#main'), YOU = 'You decide', ENOUGH = 80;
const make = (tag, props = {}, ...inside) => { const e = Object.assign(document.createElement(tag), props); e.append(...inside.filter(Boolean)); return e; };
const press = (className, textContent, onclick) => make('button', { type: 'button', className, textContent, onclick });
const outside = (href, textContent) => /^https:\/\/(github\.com\/|claude\.com\/download$)/.test(href) ? make('a', { href, textContent, target: '_blank', rel: 'noopener noreferrer' }) : '';
let turn = 0, call = null, pinned = null, open = '', state = { step: '' }, library = null, draft = '';

async function post(path, body, signal) {
  let reply, got;
  try { reply = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal }); got = await reply.json(); }
  catch (e) { if (e.name === 'AbortError') throw e; throw new Error('The app stopped answering. Close it and open it again.'); }
  if (!reply.ok) throw new Error(got.error);
  return got;
}
const run = async (name, ...given) => (await post('/api/run', { name, given })).got;

/** A new screen. Everything that was still under way for the old one is dropped. */
function screen(kind, ...inside) {
  turn += 1; call?.abort(); call = null; onkeydown = null;
  main.className = kind; main.replaceChildren(...inside); main.scrollTop = 0;
  $('#to-library').toggleAttribute('aria-current', kind === 'shelf'); $('#to-brain').toggleAttribute('aria-current', kind === 'brain');
  for (const b of document.querySelectorAll('#jobs button[data-id]')) b.toggleAttribute('aria-current', b.dataset.id === open);
  return turn;
}

/** Who thinks right now, by name. */
const thinker = () => state.step === 'service' ? state.name : 'Qwen';

/** The coin. Its rim fills with how sure it is, and the notch is where it stops asking. */
function coin(cf = null, busy = false) {
  const round = 2 * Math.PI * 44, box = make('div', { className: `coin${busy ? ' busy' : ''}` });
  box.setAttribute('aria-hidden', 'true');
  box.innerHTML = `<svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="49" fill="#1f0b01"/><circle cx="50" cy="50" r="44" fill="none" stroke="#6b3f27" stroke-width="6"/>
<circle class="ring" cx="50" cy="50" r="44" fill="none" stroke="#ff5200" stroke-width="6" stroke-dasharray="${round}" stroke-dashoffset="${round * (1 - (cf ?? 100) / 100)}" transform="rotate(-90 50 50)"/>
${cf === null ? '' : `<path d="M50 1v10" stroke="#fff" stroke-width="2.4" transform="rotate(${ENOUGH * 3.6} 50 50)"/>`}<circle cx="50" cy="50" r="38" fill="#fff"/>
<path transform="translate(50 50) scale(.84) translate(-64 -64)" d="M82.500 48.500C77 35 45.500 34 45.500 50.500C45.500 62 56 61.500 64 64C72 66.500 82.500 66 82.500 77.500C82.500 94 51 93 45.500 79.500" fill="none" stroke="#ff5200" stroke-width="12.500" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  return box;
}

// ---------------------------------------------------------------- the brain

async function look(body = {}) {
  const before = state.step;
  try { state = await post('/api/qwen', body); } catch { state = { step: 'gone' }; }
  const line = $('#qwen'), chip = (state.device || '').replace(/ Laptop GPU|\(R\)|\(TM\)/g, '');
  const says = {
    missing: ['', 'Not on this computer yet'], loading: ['busy', `Downloading, ${Math.floor((state.progress || 0) * 100)}%`], checking: ['busy', 'Checking the download'], starting: ['busy', 'Waking up'],
    ready: ['on', `Ready, on ${chip}`], resting: ['', 'Resting. It wakes when you ask'], failed: ['', state.problem], gone: ['', 'The app stopped answering'], service: ['on', `Your text goes to ${state.label}`],
    outside: state.ready ? ['on', state.chosen?.local ? 'Runs on this computer' : `Answers from ${state.chosen?.label}, outside this computer`] : ['', state.message],
  }[state.step] || ['', ''];
  line.className = `qwen ${says[0]}`;
  if (line.dataset.says !== says[1]) { line.dataset.says = says[1]; line.replaceChildren(make('b', { textContent: state.name || state.chosen?.model || 'No model' }), says[1]); }
  $('#to-brain').hidden = state.step === 'outside';
  const without = (step) => ['missing', 'loading', 'checking'].includes(step);
  if (main.className === 'home' && without(before) !== without(state.step)) home();
  else if (main.className === 'home' && without(state.step)) progress();
}
(async function watch() { await look(); setTimeout(watch, ['loading', 'checking', 'starting'].includes(state.step) ? 700 : 4000); })();

function progress() {
  const box = $('.get'); if (!box) return;
  const on = state.step !== 'missing', percent = (state.progress || 0) * 100;
  box.querySelector('.load').hidden = !on && !percent;
  box.querySelector('.load i').style.width = `${percent}%`;
  box.querySelector('.note').textContent = state.step === 'checking' ? 'Checking that it arrived whole.' : on ? `${(state.progress * state.gigabytes).toFixed(2)} of ${state.gigabytes} GB. You can browse the library meanwhile.` : state.problem ? `${state.problem}.` : '';
  const b = box.querySelector('.btn');
  b.hidden = state.step === 'checking';
  b.textContent = on ? 'Pause' : percent || state.problem ? 'Go on' : `Download Qwen, ${state.gigabytes} GB`;
}

// ---------------------------------------------------------------- screens

function home() {
  open = '';
  if (['missing', 'loading', 'checking'].includes(state.step)) {
    screen('home', coin(), make('div', { className: 'get' }, make('h1', { textContent: 'First, the brain' }),
      make('p', { textContent: 'SkillAsk thinks with Qwen, an open AI model. It downloads once from Hugging Face and then runs on this computer, so what you type stays here.' }),
      make('div', { className: 'load' }, make('i')), make('p', { className: 'note' }), make('div', { className: 'foot' }, press('btn', '', () => look({ do: state.step === 'missing' ? 'load' : 'pause' })), press('link', 'Sign in or use your own key instead', () => brains('openrouter')))));
    progress();
    return;
  }
  const text = make('textarea', { id: 'text', rows: 1, maxLength: 8000, required: true, value: draft, placeholder: 'An online shop for my pottery' }), under = make('div', { className: 'under' });
  if (pinned) under.append(`With the skill ${pinned.name}`, press('link', 'Remove it', () => { pinned = null; home(); }));
  if (state.step === 'service') under.append(`What you type goes to ${state.label}, which may charge you for it.`);
  text.oninput = () => { draft = text.value; };
  const form = make('form', {}, make('label', { htmlFor: 'text', textContent: 'Say it in your own words. A few are enough.' }), make('div', { className: 'ask' }, text, make('button', { className: 'btn', textContent: 'Ask me' })), under);
  form.onsubmit = (e) => { e.preventDefault(); const request = text.value.trim(); if (request) { draft = ''; think({ request, decisions: [], confidence: 0 }, { request }); } };
  text.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } };
  screen('home', coin(), make('h1', { textContent: 'What should your agent build?' }), form);
  text.focus();
  if (state.step === 'resting') look({ do: 'wake' });
}

function gauge(s, busy) {
  const cf = Math.round(s.confidence * 100), all = s.decisions;
  const under = (from) => all.map((d, n) => [d, n]).filter(([d]) => d.from === from).map(([d, n]) => make('li', { className: d.settled ? 'yes' : s.ask && n === s.about ? 'now' : '' }, d.what, all.some((x) => x.from === n) && make('ul', {}, ...under(n))));
  return make('aside', { className: 'cf' }, coin(cf, busy), make('b', { textContent: `${cf}%` }), make('p', { textContent: 'sure what you need' }), make('p', { className: 'rule', textContent: `At ${ENOUGH}% it stops asking.` }), all.length && make('ul', {}, ...under(-1)));
}

/** One step of mind.py. `body` is what /api/talk takes. */
async function think(s, body) {
  const doing = 'request' in body ? 'Reading your request' : body.do === 'construct' ? 'Writing a skill for you' : body.do === 'enough' ? 'Looking for a skill' : 'Thinking about your answer';
  const more = make('p', { className: 'about', textContent: s.request }), mine = screen('', make('div', { className: 'talk' }, make('div', {}, more, make('h1', { textContent: doing }), make('div', { className: 'foot' }, press('link', 'Stop', home))), gauge(s, true)));
  $('h1').setAttribute('role', 'status');
  if (['resting', 'starting'].includes(state.step)) more.after(make('p', { className: 'about', textContent: 'Qwen is waking up first. That can take a little while.' }));
  call = new AbortController();
  try {
    const got = await post('/api/talk', body, call.signal);
    if (mine !== turn) return;
    const next = { ...got.state, id: got.id };
    if (next.ask) question(next); else { past(); done(next); }
  } catch (e) {
    if (mine !== turn) return;
    look();
    screen('', make('div', { className: 'talk' }, make('div', {}, make('p', { className: 'about', textContent: s.request }), make('h1', { textContent: 'That step didn’t work' }), make('p', { textContent: e.message }),
      make('div', { className: 'foot' }, press('btn', 'Try again', () => think(s, body)), press('link', 'New job', () => { draft = s.request; home(); }))), gauge(s)));
  }
}

function question(s) {
  const answer = (text) => think(s, { id: s.id, answer: text }), own = make('input', { maxLength: 1000, autocomplete: 'off', placeholder: 'Or in your own words' });
  own.setAttribute('aria-label', 'Your own answer');
  const form = make('form', { className: 'own' }, own, make('button', { textContent: 'Answer' }));
  form.onsubmit = (e) => { e.preventDefault(); if (own.value.trim()) answer(own.value.trim()); };
  const h = make('h1', { tabIndex: -1, textContent: s.ask.question });
  screen('', make('div', { className: 'talk' }, make('div', {}, make('p', { className: 'about', textContent: s.understood.thing }), h,
    make('div', { className: 'answers' }, ...s.ask.options.map((o, n) => { const b = press('', '', () => answer(o)); b.append(make('kbd', { textContent: n + 1 }), make('span', { textContent: o })); return b; })), form,
    make('div', { className: 'foot' }, press('link', 'Let the agent decide this', () => answer(YOU)), press('link', 'Enough questions, find a skill', () => think(s, { id: s.id, do: 'enough' })), press('link', 'Start over', () => { draft = s.request; home(); }))), gauge(s)));
  onkeydown = (e) => { const o = s.ask.options[e.key - 1]; if (o && document.activeElement !== own && !e.ctrlKey && !e.metaKey && !e.altKey) answer(o); };
  h.focus();
}

const origin = (c) => c.repo === 'SkillAsk' ? 'SkillAsk’s own' : `${c.repo} on GitHub, ${c.licence}`;

/** The end of a job: the skill on the left, the message for the agent on the right. */
function done(s, chosen) {
  open = s.id;
  const written = s.skill?.how === 'construct' ? { id: 'written', name: s.skill.name, about: s.skill.about, text: s.skill.text } : null, found = s.found || [];
  if (pinned && chosen === undefined) { chosen = pinned; pinned = null; }
  if (chosen === undefined) chosen = written || found.find((c) => c.id === s.skill?.id) || null;
  const own = chosen?.id === 'written', routed = !own && chosen && chosen.id === s.skill?.id;
  const text = make('pre', { tabIndex: 0, textContent: 'Putting it together' }), inApp = !!window.pywebview?.api?.claude, copy = press(inApp ? 'link' : 'btn', 'Copy the message'), send = inApp && press('btn', 'Send to Claude');
  const note = make('p', { textContent: inApp ? 'Claude opens with the message filled in. Read it and press Enter. For Cursor or another agent, copy it.' : 'Paste it into Claude Code, Cursor or any other coding agent.' });
  text.setAttribute('aria-label', 'The message'); copy.disabled = true; if (send) send.disabled = true; note.setAttribute('role', 'status');
  const swap = (c) => done(s, c), others = [written, ...found].filter((c) => c && c.id !== chosen?.id);
  const card = (c) => make('li', {}, make('b', { textContent: c.name }), make('p', { textContent: c.about }), make('p', { className: 'from', textContent: c.id === 'written' ? `Written by ${s.by || 'Qwen'} for this job` : origin(c) }), make('p', { className: 'do' }, press('link', 'Use this one', () => swap(c)), outside(c.url, 'Read it')));
  const words = make('input', { maxLength: 120 }), hub = make('ul', { className: 'others' }), heard = make('p', {}), go = make('button', { className: 'btn', textContent: 'Search' });
  words.setAttribute('aria-label', 'Words to search GitHub for'); heard.setAttribute('role', 'status');
  const search = make('form', { className: 'search' }, words, go);
  const body = make('div', { className: 'chosen' }, make('h2', { textContent: chosen ? chosen.name : 'No skill' }), chosen && make('p', { textContent: routed && s.choice?.why || chosen.about }),
    make('p', { className: 'from', textContent: !chosen ? 'Your agent gets your request and answers only.' : own ? `Written by ${s.by || 'Qwen'} from your answers. Nobody has tested it, so read it first.` : origin(chosen) }));
  const mine = screen('', make('div', { className: 'done' }, make('div', {}, make('p', { className: 'about', textContent: s.request }),
    make('h1', { textContent: own ? 'Nothing fitted, so you got your own skill' : routed ? 'This skill fits' : chosen ? 'Your skill, your answers' : 'Ready without a skill' }), body,
    make('details', { className: 'block' }, make('summary', { textContent: 'Use another skill' }), make('ul', { className: 'others' }, ...others.map(card)),
      make('div', { className: 'foot' }, s.understood && !written && press('link', `Have ${thinker()} write one`, () => think(s, { id: s.id, do: 'construct' })), press('link', 'Browse the library', shelf), chosen && press('link', 'Use none', () => swap(null))),
      make('p', { className: 'from', textContent: 'Or search GitHub. Only these words are sent.' }), search, heard, hub),
    s.asked.length > 0 && make('details', { className: 'block' }, make('summary', { textContent: `Your ${s.asked.length === 1 ? 'answer' : `${s.asked.length} answers`}` }), make('dl', {}, ...s.asked.flatMap((a) => [make('dt', { textContent: a.question }), make('dd', { textContent: a.answer })])))),
  make('section', { className: 'message' }, make('h2', { textContent: 'For your coding agent' }), text, send, copy, note)));
  search.onsubmit = async (e) => {
    e.preventDefault(); go.disabled = true; heard.textContent = 'Searching GitHub.';
    let got; try { got = await run('search', words.value); } catch (x) { got = { problem: x.message }; }
    go.disabled = false; if (mine !== turn) return;
    heard.textContent = got.problem ? `Nothing to show: ${got.problem}.` : `${got.found.length} found. Strangers wrote these, so read one before you use it.`;
    hub.replaceChildren(...(got.found || []).map(card));
  };
  run('words', s.request, s.understood || null).then((w) => { words.value ||= w.join(' '); }, () => {});
  (async () => {
    let used = chosen, skill = own ? written.text : '';
    if (chosen?.raw) {
      const got = await run('skill', chosen.id).catch((e) => ({ problem: e.message }));
      if (got.problem) { used = null; body.append(make('p', { className: 'from', textContent: `Its text could not be loaded: ${got.problem}. The message goes without it.` })); } else skill = got.text;
    }
    const full = await run('message', s.request, s.asked.map(({ question, answer }) => ({ question, answer })), used && !own ? used.id : '', own ? { name: written.name, text: written.text } : null);
    if (mine !== turn) return;
    text.textContent = full; copy.disabled = false; if (send) send.disabled = false;
    if (skill) {
      body.append(make('details', {}, make('summary', { textContent: 'Read the skill' }), make('pre', { tabIndex: 0, textContent: skill })));
      if (own) body.append(press('link', 'Save it as a file', () => save(skill)));
    }
  })().catch((e) => { if (mine === turn) text.textContent = e.message; });
  const take = () => {
    const r = document.createRange(); r.selectNodeContents(text); getSelection().removeAllRanges(); getSelection().addRange(r);
    if (!document.execCommand('copy')) { note.textContent = 'The message is selected. Press Ctrl+C.'; return false; }
    getSelection().removeAllRanges(); return true;
  };
  if (send) send.onclick = async () => {
    send.disabled = true;
    const copied = take(); // first: once Claude is in front, copying can fail
    const got = await window.pywebview.api.claude(text.textContent).catch(() => ({ where: '' }));
    setTimeout(() => { send.disabled = false; }, 1800);
    const byHand = copied ? 'It is copied, so' : 'Copy it here, then';
    if (got.filled) note.textContent = `${got.where === 'app' ? 'Claude is opening. Choose your project folder,' : 'Claude Code is opening in a terminal, in your home folder. There,'} read the message and press Enter.${copied ? ' If the box is empty, press Ctrl+V.' : ''}`;
    else if (got.where) note.textContent = `This message is too long to fill in. ${byHand} press Ctrl+V in Claude, then Enter.`;
    else note.replaceChildren(`Claude was not found on this computer. ${byHand} paste it into any coding agent. `, outside('https://claude.com/download', 'Get Claude'));
  };
  copy.onclick = () => {
    if (!take()) return;
    copy.textContent = 'Copied'; setTimeout(() => { copy.textContent = 'Copy the message'; }, 1800);
  };
}

async function save(text) {
  if (window.pywebview?.api?.save) { await window.pywebview.api.save('SKILL.md', text); return; }
  make('a', { download: 'SKILL.md', href: URL.createObjectURL(new Blob([text], { type: 'text/markdown' })) }).click();
}

async function shelf() {
  open = '';
  const find = make('input', { id: 'find', type: 'search', autocomplete: 'off', placeholder: 'booking, invoices, slow page' }), topics = make('div', { id: 'topics' }), count = make('p', { id: 'count', textContent: 'Loading' }), list = make('ul', { id: 'list' }), more = press('btn', 'Show more', () => { shown += 40; draw(); });
  find.setAttribute('aria-label', 'Search the library'); count.setAttribute('role', 'status'); more.hidden = true;
  const mine = screen('shelf', make('div', { className: 'lib' }, make('h1', { textContent: 'Library' }), find, topics, count, list, more));
  let topic = '', shown = 40;
  try { library ||= await run('shelves'); } catch (e) { count.textContent = e.message; return; }
  if (mine !== turn) return;
  const stem = (w) => w.length > 4 ? w.replace(/(ings?|es|s)$/, '') : w;
  function draw() {
    const words = (find.value.toLowerCase().match(/[\p{L}\p{N}+#.]+/gu) || []).map(stem);
    const got = library.filter((s) => !topic || s.topic === topic).map((s) => {
      const points = words.map((w) => s.name.toLowerCase().includes(w) ? 3 : s.about.toLowerCase().includes(w) ? 1 : 0);
      return points.includes(0) ? null : [points.reduce((a, b) => a + b, s.repo === 'SkillAsk' ? .5 : 0), s];
    }).filter(Boolean).sort((a, b) => b[0] - a[0] || a[1].name.localeCompare(b[1].name)).map(([, s]) => s);
    count.textContent = got.length ? `${got.length} ${got.length === 1 ? 'skill' : 'skills'}` : 'Nothing here. Start a job, and SkillAsk writes a skill for it.';
    list.replaceChildren(...got.slice(0, shown).map((s) => make('li', {}, make('h2', { textContent: s.name }), make('div', {}, make('p', { textContent: s.about }), make('p', { className: 'from', textContent: origin(s) }),
      make('p', { className: 'do' }, press('link', 'Use it for a job', () => { pinned = s; home(); }), outside(s.url, 'Read it'))))));
    more.hidden = got.length <= shown;
  }
  topics.append(...['', ...[...new Set(library.map((s) => s.topic))].sort((a, b) => (a === 'Other') - (b === 'Other') || a.localeCompare(b))].map((name) => {
    const b = press('', name || 'All', () => { topic = name; shown = 40; for (const o of topics.children) o.setAttribute('aria-pressed', o === b); draw(); });
    b.setAttribute('aria-pressed', !name); return b;
  }));
  find.oninput = () => { shown = 40; draw(); };
  draw(); find.focus();
}

// ---------------------------------------------------------------- choosing the brain

/** Qwen, or a service with the person's own key. `on` is the one shown at the side. */
async function brains(on) {
  open = '';
  const list = make('div', { className: 'pick' }), side = make('section', { className: 'one' });
  const mine = screen('brain', make('div', { className: 'brains' }, make('h1', { textContent: 'Who does the thinking?' }), make('div', { className: 'pair' }, list, side)));
  let all;
  const tell = async (body) => { all = await post('/api/brain', body); await look(); return all; };
  const inUse = (id) => all.use === id;
  function rows() {
    list.replaceChildren(...[{ id: 'qwen', label: 'Qwen' }, ...all.services].map((s) => {
      const b = press('', '', () => { on = s.id; rows(); detail(); });
      b.append(make('span', { textContent: s.label }), make('small', { textContent: inUse(s.id) ? 'In use' : s.id === 'qwen' ? 'Free, on this computer' : s.key ? 'Key saved' : '' }));
      b.toggleAttribute('aria-current', s.id === on); return b;
    }));
  }
  function detail(models) {
    const s = all.services.find((x) => x.id === on), said = make('p', {}); said.setAttribute('role', 'status');
    if (!s) {
      const away = ['missing', 'loading', 'checking'].includes(all.qwen.step);
      side.replaceChildren(make('h2', { textContent: 'Qwen' }), make('p', { textContent: `An open AI model that runs inside the app. It costs nothing, and what you type stays on this computer.${away ? ` It is a download of ${all.qwen.gigabytes} GB, once.` : ''}` }),
        inUse('qwen') && !away ? make('p', { textContent: 'It is in use now.' }) : press('btn', inUse('qwen') ? 'Go to the download' : 'Use Qwen', async () => { try { if (!inUse('qwen')) await tell({ do: 'use', service: 'qwen' }); if (mine === turn) home(); } catch (e) { said.textContent = e.message; } }), said);
      return;
    }
    const byLink = s.id === 'openrouter' && !s.key;
    const key = make('input', { id: 'key', type: 'password', autocomplete: 'off', spellcheck: false, maxLength: 600, placeholder: s.key ? 'Paste another key to replace it' : `Paste your ${s.label} key` }), go = make('button', { className: 'btn', textContent: 'Check key' });
    const form = make('form', {}, make('label', { htmlFor: 'key', textContent: s.key ? 'Your key is saved' : 'Your key' }), make('div', { className: 'keyed' }, key, go)), choice = make('div', {});
    const ask = async (body, wait) => {
      go.disabled = true; said.textContent = wait;
      try { const got = await tell(body); if (mine === turn && on === s.id) { rows(); detail(got.models); } } catch (e) { if (mine === turn) { go.disabled = false; said.textContent = `${e.message}.`; } }
    };
    form.onsubmit = (e) => { e.preventDefault(); const given = key.value; key.value = ''; if (given.trim()) ask({ do: 'models', service: s.id, key: given }, `Asking ${s.label} whether it takes this key.`); };
    side.replaceChildren(make('h2', { textContent: s.label }), make('p', { textContent: `Your request and your answers go to ${s.label}. It charges you for them by its own prices, and a job takes several questions.` }),
      ...(byLink ? [make('p', { textContent: 'One account, models from many companies. Your browser opens, you say yes, and you come back here. You can set a spending limit there.' }), all.signing ? make('p', { className: 'foot' }, press('link', 'Stop waiting', () => ask({ do: 'stop', service: s.id }, ''))) : press('btn', 'Sign in with OpenRouter', () => ask({ do: 'signin', service: s.id }, 'Opening your browser.')), said, make('details', { className: 'block' }, make('summary', { textContent: 'Or paste a key' }), form)] : [form, said]), choice,
      make('div', { className: 'foot' }, make('a', { className: 'link', href: s.page, target: '_blank', rel: 'noopener noreferrer', textContent: `Get a key from ${s.label}` }), s.key && press('link', 'Remove my key', () => ask({ do: 'forget', service: s.id }, 'Removing it.'))));
    if (byLink && all.signing) { said.textContent = 'Waiting for you to finish in the browser.'; signing(); } else if (byLink && all.problem) said.textContent = `${all.problem}.`;
    if (models) {
      const find = make('input', { id: 'which', type: 'search', autocomplete: 'off', placeholder: `Search ${models.length} models` }), names = make('div', { className: 'names' });
      const draw = () => {
        const words = find.value.toLowerCase().split(/\s+/).filter(Boolean), got = models.filter((m) => words.every((w) => m.toLowerCase().includes(w)));
        names.replaceChildren(...got.slice(0, 80).map((m) => { const b = press('', m, async () => { try { await tell({ do: 'use', service: s.id, model: m }); if (mine === turn) home(); } catch (e) { said.textContent = e.message; } }); b.toggleAttribute('aria-current', inUse(s.id) && m === s.model); return b; }),
          ...(got.length > 80 ? [make('p', { textContent: `${got.length - 80} more. Type to find them.` })] : []));
      };
      find.oninput = draw; draw(); choice.append(make('label', { htmlFor: 'which', textContent: 'Pick the model that should think' }), find, names); find.focus();
    } else if (s.key) {
      choice.append(make('p', { textContent: inUse(s.id) ? `${s.model} is in use now.` : s.model ? `Last used with ${s.model}.` : 'Now pick a model.' }), make('div', { className: 'foot' },
        !inUse(s.id) && s.model && press('btn', `Use ${s.model}`, async () => { try { await tell({ do: 'use', service: s.id, model: s.model }); if (mine === turn) home(); } catch (e) { said.textContent = e.message; } }),
        press(inUse(s.id) || s.model ? 'link' : 'btn', inUse(s.id) ? 'Pick another model' : 'Pick a model', () => ask({ do: 'models', service: s.id }, `Asking ${s.label} for its models.`))));
    } else if (!byLink) key.focus();
  }
  /** Looks every second whether the person is back from the browser. */
  let looking = false;
  async function signing() {
    if (looking) return; looking = true;
    try {
      while (mine === turn && all.signing) { await new Promise((r) => setTimeout(r, 1000)); if (mine === turn) all = await post('/api/brain', {}); }
    } catch { all.signing = false; }
    looking = false; if (mine !== turn) return;
    const back = all.services.find((x) => x.id === 'openrouter');
    if (back.key) { on = 'openrouter'; try { const got = await tell({ do: 'models', service: 'openrouter' }); if (mine === turn) { rows(); detail(got.models); } return; } catch { /* the buttons below help */ } }
    if (mine === turn) { rows(); if (on === 'openrouter') detail(); }
  }
  try { all = await post('/api/brain', {}); } catch (e) { side.replaceChildren(make('p', { textContent: e.message })); return; }
  if (mine !== turn) return;
  on ||= all.use; rows(); detail();
}

// ---------------------------------------------------------------- earlier jobs

async function past(body = {}) {
  let got; try { got = await post('/api/jobs', body); } catch { return; }
  $('#past').hidden = !got.jobs.length;
  $('#jobs').replaceChildren(...got.jobs.map((j) => {
    const b = press('', j.request, async () => { try { const { id, state: s } = await post('/api/jobs', { open: j.id }); pinned = null; done({ ...s, id }); } catch { past(); } });
    b.dataset.id = j.id; b.title = j.skill ? `Skill: ${j.skill}` : 'No skill'; b.toggleAttribute('aria-current', j.id === open);
    const x = press('gone', '×', () => { if (open === j.id) home(); past({ forget: j.id }); }); x.setAttribute('aria-label', `Delete ${j.request}`);
    return make('li', {}, b, x);
  }));
}
$('#forget').onclick = (e) => {
  const b = e.currentTarget;
  if (b.dataset.sure) { delete b.dataset.sure; b.textContent = 'Delete all'; home(); past({ forget: 'all' }); return; }
  b.dataset.sure = 1; b.textContent = 'Really delete all?'; setTimeout(() => { delete b.dataset.sure; b.textContent = 'Delete all'; }, 4000);
};
$('#new').onclick = home; $('#to-library').onclick = shelf; $('#to-brain').onclick = () => brains();
past(); home();
