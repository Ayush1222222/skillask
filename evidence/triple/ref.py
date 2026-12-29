"""My own reference apps, used only to prove the tests."""
BASE = r'''
import json, os, re, sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
DB = os.environ.get("DB_PATH", "data.db")
class Bad(Exception):
    def __init__(s, code, msg): s.code, s.msg = code, msg
def con():
    c = sqlite3.connect(DB, timeout=20, isolation_level=None); c.row_factory = sqlite3.Row; return c
def text(b, k, lo, hi):
    v = b.get(k)
    if not isinstance(v, str) or not lo <= len(v.strip()) <= hi: raise Bad(400, k + " is not valid")
    return v.strip()
#TASK
class H(BaseHTTPRequestHandler):
    def log_message(s, *a): pass
    def out(s, code, body, kind="application/json"):
        d = body if isinstance(body, bytes) else json.dumps(body).encode()
        s.send_response(code); s.send_header("Content-Type", kind); s.send_header("Content-Length", str(len(d))); s.end_headers(); s.wfile.write(d)
    def go(s):
        raw = s.rfile.read(int(s.headers.get("Content-Length") or 0))
        if s.command == "GET" and s.path == "/": return s.out(200, Path(__file__).with_name("index.html").read_bytes(), "text/html; charset=utf-8")
        c = con()
        try:
            c.execute("BEGIN IMMEDIATE")
            for m, p, f in ROUTES:
                g = re.fullmatch(p, s.path)
                if m == s.command and g:
                    b = {}
                    if f.__name__ in BODY:
                        try: b = json.loads(raw)
                        except ValueError: raise Bad(400, "not JSON")
                        if not isinstance(b, dict): raise Bad(400, "not an object")
                    r = f(c, b, *g.groups()); c.execute("COMMIT"); return s.out(*r)
            raise Bad(404, "not found")
        except Bad as e:
            c.execute("ROLLBACK"); s.out(e.code, {"error": e.msg})
        finally: c.close()
    do_GET = do_POST = do_DELETE = go
c = con(); setup(c); c.close()
ThreadingHTTPServer.request_queue_size = 64
ThreadingHTTPServer(("127.0.0.1", int(os.environ.get("PORT", 8000))), H).serve_forever()
'''
SERVER = {
"supper": r'''
import uuid
def setup(c):
    c.execute("create table if not exists s(id text primary key,name,price int,left int)"); c.execute("create table if not exists b(ref text primary key,s,name,email,people int)")
    c.executemany("insert or ignore into s values(?,?,?,?)", [("thai","Thai Night",38,6),("sicily","Sicilian Sunday",44,4),("smoke","Smokehouse",52,0)])
def suppers(c, b): return 200, [dict(r) for r in c.execute("select * from s order by rowid")]
def book(c, b):
    n, e, k = text(b,"name",1,80), text(b,"email",3,200), b.get("people")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", e): raise Bad(400, "email is not valid")
    if type(k) is not int or not 1 <= k <= 6: raise Bad(400, "people is not valid")
    r = c.execute("select * from s where id=?", (text(b,"supper",1,40),)).fetchone()
    if not r: raise Bad(404, "no such supper")
    if r["left"] < k: raise Bad(409, "not enough seats")
    c.execute("update s set left=left-? where id=?", (k, r["id"])); ref = uuid.uuid4().hex[:8].upper()
    c.execute("insert into b values(?,?,?,?,?)", (ref, r["id"], n, e, k))
    return 201, {"ref": ref, "total": round(r["price"]*k*(0.9 if k >= 4 else 1), 2)}
def cancel(c, b, ref):
    r = c.execute("select * from b where ref=?", (ref,)).fetchone()
    if not r: raise Bad(404, "no such booking")
    c.execute("delete from b where ref=?", (ref,)); c.execute("update s set left=left+? where id=?", (r["people"], r["s"]))
    return 200, {"ok": True}
BODY = {"book"}
ROUTES = [("GET","/api/suppers",suppers),("POST","/api/bookings",book),("DELETE","/api/bookings/([^/]+)",cancel)]
''',
"tools": r'''
def setup(c):
    c.execute("create table if not exists t(id integer primary key,name text collate nocase unique,borrower)")
    if not c.execute("select count(*) from t").fetchone()[0]: c.executemany("insert into t(name) values(?)", [(x,) for x in ("Cordless drill","Extension ladder","Tile cutter","Hedge trimmer")])
def one(c, i):
    r = c.execute("select * from t where id=?", (i,)).fetchone()
    if not r: raise Bad(404, "no such tool")
    return dict(r)
def tools(c, b): return 200, [dict(r) for r in c.execute("select * from t order by id")]
def add(c, b):
    n = text(b,"name",1,60)
    if c.execute("select 1 from t where name=?", (n,)).fetchone(): raise Bad(409, "already in the list")
    return 201, one(c, c.execute("insert into t(name) values(?)", (n,)).lastrowid)
def borrow(c, b, i):
    w = text(b,"who",1,40)
    if one(c, i)["borrower"]: raise Bad(409, "already out")
    c.execute("update t set borrower=? where id=?", (w, i)); return 200, one(c, i)
def back(c, b, i):
    if not one(c, i)["borrower"]: raise Bad(409, "already in")
    c.execute("update t set borrower=null where id=?", (i,)); return 200, one(c, i)
BODY = {"add","borrow"}
ROUTES = [("GET","/api/tools",tools),("POST","/api/tools",add),("POST",r"/api/tools/(\w+)/borrow",borrow),("POST",r"/api/tools/(\w+)/return",back)]
''',
"ideas": r'''
def setup(c):
    c.execute("create table if not exists t(id integer primary key,title text collate nocase unique,votes int default 0,done int default 0)"); c.execute("create table if not exists v(i int,who text collate nocase,unique(i,who))")
    if not c.execute("select count(*) from t").fetchone()[0]: c.executemany("insert into t(title,votes) values(?,?)", [("Bench by the pond",2),("Repair the footbridge",5),("Saturday film night",0)])
def shape(r): return {**dict(r), "done": bool(r["done"])}
def one(c, i):
    r = c.execute("select * from t where id=?", (i,)).fetchone()
    if not r: raise Bad(404, "no such idea")
    return shape(r)
def ideas(c, b): return 200, [shape(r) for r in c.execute("select * from t order by votes desc,id")]
def add(c, b):
    n = text(b,"title",3,80)
    if c.execute("select 1 from t where title=?", (n,)).fetchone(): raise Bad(409, "already suggested")
    return 201, one(c, c.execute("insert into t(title) values(?)", (n,)).lastrowid)
def vote(c, b, i):
    w = text(b,"voter",1,40)
    if one(c, i)["done"]: raise Bad(409, "already done")
    if c.execute("select 1 from v where i=? and who=?", (i, w)).fetchone(): raise Bad(409, "you already voted")
    c.execute("insert into v values(?,?)", (i, w)); c.execute("update t set votes=votes+1 where id=?", (i,)); return 200, one(c, i)
def done(c, b, i):
    one(c, i); c.execute("update t set done=1 where id=?", (i,)); return 200, one(c, i)
BODY = {"add","vote"}
ROUTES = [("GET","/api/ideas",ideas),("POST","/api/ideas",add),("POST",r"/api/ideas/(\w+)/vote",vote),("POST",r"/api/ideas/(\w+)/done",done)]
'''}
JS = r'''<!doctype html><meta charset=utf-8><title>ref</title><p data-test=message id=m></p>#HTML<script>
const $=i=>document.getElementById(i),T=n=>`data-test="${n}"`,E=s=>String(s).replace(/[&<>"]/g,c=>'&#'+c.charCodeAt()+';');
async function api(m,u,b){try{const r=await fetch(u,{method:m,body:b&&JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error);$('m').textContent='';return j}catch(e){$('m').textContent=e.message||'Server not reached';return null}}
#JS</script>'''
PAGE = {
"supper": ('<div id=l></div><input type=number id=k value=1 min=1 max=6 data-test=people><b id=t data-test=total></b><input id=n data-test=name><input id=e data-test=email><button id=g data-test=book>Book</button><p id=r></p>', r'''
let S=[],c=null,busy=0;function tot(){const s=S.find(x=>x.id==c),k=+$('k').value;$('t').textContent=s?'£'+(s.price*k*(k>=4?.9:1)).toFixed(2):''}
async function load(){const s=await api('GET','/api/suppers');if(s){S=s;$('l').innerHTML=s.map(x=>`<button ${T('pick-'+x.id)} onclick="c='${x.id}';tot()" ${x.left?'':'disabled'}>${E(x.name)} ${x.left?'':'Full'}</button><i ${T('left-'+x.id)}>${x.left}</i>`).join('');tot()}}
$('k').oninput=tot;$('g').onclick=async()=>{if(busy)return;busy=1;const j=await api('POST','/api/bookings',{supper:c,name:$('n').value,email:$('e').value,people:+$('k').value});busy=0;if(!j)return;$('r').innerHTML=`<b ${T('ref')}>${j.ref}</b><button ${T('cancel')}>Cancel</button>`;$('r').lastChild.onclick=async()=>{if(await api('DELETE','/api/bookings/'+j.ref)){$('r').innerHTML='';load()}};load()};load()'''),
"tools": ('<input id=w data-test=who><input id=q data-test=search><b id=c data-test=in-count></b><ul id=l></ul><input id=n data-test=new-name><button id=a data-test=add>Add</button>', r'''
let L=[];function draw(){$('c').textContent=L.filter(t=>!t.borrower).length;$('l').innerHTML=L.filter(t=>t.name.toLowerCase().includes($('q').value.toLowerCase())).map(t=>`<li ${T('tool')}><b ${T('tool-name')}>${E(t.name)}</b> <i ${T('status')}>${t.borrower?'Out with '+E(t.borrower):'In'}</i><button ${T(t.borrower?'return':'borrow')} onclick="go(${t.id},'${t.borrower?'return':'borrow'}')">${t.borrower?'Return':'Borrow'}</button></li>`).join('')}
async function load(){const s=await api('GET','/api/tools');if(s){L=s;draw()}}
async function go(i,k){if(await api('POST',`/api/tools/${i}/${k}`,{who:$('w').value}))load()}
$('q').oninput=draw;$('a').onclick=async()=>{if(await api('POST','/api/tools',{name:$('n').value})){$('n').value='';load()}};load()'''),
"ideas": ('<input id=w data-test=voter><input id=n data-test=title><button id=a data-test=add>Add</button><ul id=l></ul>', r'''
async function load(){const s=await api('GET','/api/ideas');if(s)$('l').innerHTML=s.map(t=>`<li ${T('idea')}><b ${T('idea-title')}>${E(t.title)}</b><i ${T('votes')}>${t.votes}</i><button ${T('vote')} ${t.done?'disabled':''} onclick="go(${t.id},'vote')">Vote</button><button ${T('done')} onclick="go(${t.id},'done')">Done</button></li>`).join('')}
async function go(i,k){if(await api('POST',`/api/ideas/${i}/${k}`,{voter:$('w').value}))load()}
$('a').onclick=async()=>{if(await api('POST','/api/ideas',{title:$('n').value})){$('n').value='';load()}};load()''')}
def files(task):
    h, j = PAGE[task]
    return {"server.py": BASE.replace("#TASK", SERVER[task]), "index.html": JS.replace("#HTML", h).replace("#JS", j)}
