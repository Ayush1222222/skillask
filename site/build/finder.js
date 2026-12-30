// Runs SkillAsk's own Python code in the visitor's browser, in a worker so that the page stays smooth.
// Only `search` opens a connection, to GitHub's two addresses, after the visitor pressed the button.
const at = new URL('.', import.meta.url);
const bytes = async (name) => { const r = await fetch(new URL(name, at)); if (!r.ok) throw new Error(`${name}: ${r.status}`); return new Uint8Array(await r.arrayBuffer()); };

async function start() {
  const parts = await (await fetch(new URL('parts.json', at))).json();
  const [{ loadPyodide }, yaml, app] = await Promise.all([import(new URL('pyodide.mjs', at)), bytes(parts.yaml), bytes('app.zip')]);
  const py = await loadPyodide({ indexURL: at.href });
  py.unpackArchive(yaml, 'whl');
  py.unpackArchive(app, 'zip', { extractDir: '/app' });
  py.runPython('import os, sys\nos.environ["SKILLASK_HOME"] = "/tmp/skillask"\nsys.path.insert(0, "/app")\nfrom skillask import in_page\nimport json');
  const run = py.runPython('lambda name, given: json.dumps(getattr(in_page, name)(*json.loads(given)))');
  return (name, ...given) => JSON.parse(run(name, JSON.stringify(given)));
}
const ready = start();
ready.then(() => postMessage({ ready: true }), (e) => postMessage({ failed: String(e) }));

async function page(url) {
  try {
    const r = await fetch(url, { credentials: 'omit', referrerPolicy: 'no-referrer', redirect: 'error', signal: AbortSignal.timeout(25000) });
    return [url, { status: r.status, text: r.ok ? await r.text() : '' }];
  } catch { return [url, { status: 0, text: '' }]; }
}

async function search(call, words) {
  const pages = {};
  for (let round = 0; round < 6; round += 1) {
    const got = call('search', words, pages);
    if (!got.need) return got;
    Object.assign(pages, Object.fromEntries(await Promise.all(got.need.map(page))));
  }
  return { problem: 'the search did not end' };
}

onmessage = async ({ data: { id, name, given } }) => {
  try { const call = await ready; postMessage({ id, got: name === 'search' ? await search(call, ...given) : call(name, ...given) }); }
  catch (e) { postMessage({ id, failed: String(e) }); }
};
