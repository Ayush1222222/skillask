"""The reference apps pass every test, and every planted fault is caught by the test meant for it."""
import sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from playwright.sync_api import sync_playwright
import ref, tests
S, H = "server.py", "index.html"
BUGS = [
 ("supper","opens_clean",H,"load()</script>","load();$('zz').x=1</script>"),("tools","opens_clean",H,"load()</script>","load();setTimeout(()=>$('m').textContent=\"Can't reach the server\",200)</script>"),("ideas","opens_clean",H,"load()</script>","load();nope()</script>"),
 ("supper","s_list",S,"order by rowid","order by name"),("supper","s_book",S,"k >= 4","k > 4"),("supper","s_full",S,'raise Bad(409, "not enough seats")',"pass"),("supper","s_cancel",S,"left=left+?","left=left+0*?"),("supper","s_page",H,"${x.left?'':'disabled'}",""),("supper","s_page",H,"k>=4?.9:1","1"),
 ("supper","s_rush",S,'BEGIN IMMEDIATE");','BEGIN");') if False else ("supper","s_rush",S,'c.execute("BEGIN IMMEDIATE")','pass'),("supper","s_bad",S,"type(k) is not int or",""),("supper","s_bad",S,'except ValueError: raise Bad(400, "not JSON")',"except KeyError: pass"),("supper","s_restart",S,"insert or ignore","insert or replace"),
 ("supper","s_down",H,"$('m').textContent=e.message||'Server not reached';",""),("supper","s_twice",H,"if(busy)return;",""),("supper","s_taken",H,"if(!r.ok)throw Error(j.error);",""),
 ("tools","t_list",S,"from t order by id","from t order by name"),("tools","t_add",S,"collate nocase",""),("tools","t_borrow",S,'raise Bad(409, "already in")',"pass"),("tools","t_page",H,"L.filter(t=>!t.borrower).length","L.length"),("tools","t_search",H,"$('q').value.toLowerCase()","$('q').value"),
 ("tools","t_rush",S,'c.execute("BEGIN IMMEDIATE")','pass'),("tools","t_bad",S,"not isinstance(v, str) or","v is None or"),("tools","t_restart",S,"def setup(c):","def setup(c):\n    c.execute('drop table if exists t')"),("tools","t_down",H,"if(await api('POST','/api/tools',{name:$('n').value})){$('n').value='';load()}","await api('POST','/api/tools',{name:$('n').value});$('n').value='';load()"),("tools","t_hostile",H,"E(t.name)","t.name"),("tools","t_taken",H,"if(!r.ok)throw Error(j.error);",""),
 ("ideas","i_list",S,"votes desc,id","id"),("ideas","i_add",S,"title text collate nocase","title text"),("ideas","i_vote",S,"who text collate nocase","who text"),("ideas","i_done",S,'raise Bad(409, "already done")',"pass"),("ideas","i_page",H,"${t.done?'disabled':''}",""),("ideas","i_order",H,"s.map(","s.sort((a,b)=>a.id-b.id).map("),
 ("ideas","i_rush",S,'c.execute("BEGIN IMMEDIATE")','pass'),("ideas","i_bad",S,"<= hi","<= 999"),("ideas","i_restart",S,'"create table if not exists v(','"drop table if exists v"); c.execute("create table v('),("ideas","i_down",H,"$('m').textContent=e.message||'Server not reached';",""),("ideas","i_hostile",H,"E(t.title)","t.title"),
]
def one(job):
    task, name, files = job
    with tempfile.TemporaryDirectory() as d, sync_playwright() as p:
        for n, t in files.items(): (Path(d)/n).write_text(t, encoding="utf-8")
        b = p.chromium.launch(); 
        if name: got = {"x": {name: tests.once(b, Path(d), getattr(tests, name))}}
        else: got = tests.grade(b, Path(d), task)
        b.close()
    return task, name, {k: v for g in got.values() for k, v in g.items() if v}
if __name__ == "__main__":
    jobs = [(t, None, ref.files(t)) for t in tests.TESTS] * 2
    for task, name, f, old, new in BUGS:
        files = ref.files(task); assert files[f].count(old) == 1, (task, name, old, files[f].count(old))
        files[f] = files[f].replace(old, new); jobs.append((task, name, files))
    missing = {t.__name__ for k in tests.TESTS.values() for ts in k.values() for t in ts} - {b[1] for b in BUGS}; assert not missing, missing
    bad = 0
    with ProcessPoolExecutor(6) as pool:
        for task, name, failed in pool.map(one, jobs):
            ok = bool(failed) if name else not failed; bad += not ok
            if not name or not ok: print("ok " if ok else "BAD", task, name or "reference", failed)
    print(len(BUGS), "planted faults,", bad, "wrong"); sys.exit(bool(bad))
