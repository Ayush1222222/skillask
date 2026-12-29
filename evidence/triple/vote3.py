"""Blind voting page for full apps: vote3.py <tasks,comma> [arms,comma]. For each option: its first in-time run."""
import json, random, secrets, sys
from pathlib import Path
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "frontend_pick"))
from build_vote import clean, picture  # noqa: E402
from briefs import BRIEFS  # noqa: E402
NAMES = {"supper": "a supper club's booking site", "tools": "a neighbourhood tool library", "ideas": "a village ideas board"}
# A stand-in server inside the page, the same for every version, so that buttons work while voting.
MOCK = r"""<script>(()=>{const J=(s,b)=>new Response(JSON.stringify(b),{status:s,headers:{'Content-Type':'application/json'}}),E=(s,t)=>J(s,{error:t}),str=(x,a,b)=>typeof x==='string'&&x.trim().length>=a&&x.trim().length<=b;
const D={supper:{s:[['thai','Thai Night',38,6],['sicily','Sicilian Sunday',44,4],['smoke','Smokehouse',52,0]].map(a=>({id:a[0],name:a[1],price:a[2],left:a[3]})),b:{}},tools:['Cordless drill','Extension ladder','Tile cutter','Hedge trimmer'].map((n,i)=>({id:i+1,name:n,borrower:null})),ideas:[['Bench by the pond',2],['Repair the footbridge',5],['Saturday film night',0]].map((a,i)=>({id:i+1,title:a[0],votes:a[1],done:false,w:[]}))};
const shape=x=>({id:x.id,title:x.title,votes:x.votes,done:x.done});
function go(m,p,b){let g,x;
if(p==='/api/suppers')return J(200,D.supper.s);
if(p==='/api/bookings'&&m==='POST'){x=D.supper.s.find(s=>s.id===b.supper);if(!str(b.name,1,80))return E(400,'Please enter your name');if(!/^\S+@\S+\.\S+$/.test(b.email||''))return E(400,'Please enter a valid email');if(!Number.isInteger(b.people)||b.people<1||b.people>6)return E(400,'Choose 1 to 6 people');if(!x)return E(404,'Unknown supper');if(x.left<b.people)return E(409,'Not enough seats left');x.left-=b.people;const r='FF'+Math.random().toString(36).slice(2,8).toUpperCase();D.supper.b[r]=[x,b.people];return J(201,{ref:r,total:Math.round(x.price*b.people*(b.people>3?90:100))/100})}
if(g=p.match(/^\/api\/bookings\/(.+)$/)){x=D.supper.b[decodeURIComponent(g[1])];if(!x)return E(404,'No such booking');x[0].left+=x[1];delete D.supper.b[decodeURIComponent(g[1])];return J(200,{ok:true})}
if(p==='/api/tools'){if(m==='GET')return J(200,D.tools);if(!str(b.name,1,60))return E(400,'Please enter a name');if(D.tools.some(t=>t.name.toLowerCase()===b.name.trim().toLowerCase()))return E(409,'That tool is already listed');x={id:D.tools.length+1,name:b.name.trim(),borrower:null};D.tools.push(x);return J(201,x)}
if(g=p.match(/^\/api\/tools\/(\d+)\/(borrow|return)$/)){x=D.tools.find(t=>t.id==g[1]);if(!x)return E(404,'Unknown tool');if(g[2]==='borrow'){if(!str(b.who,1,40))return E(400,'Please enter your name');if(x.borrower)return E(409,'Already out');x.borrower=b.who.trim()}else{if(!x.borrower)return E(409,'Already in');x.borrower=null}return J(200,x)}
if(p==='/api/ideas'){if(m==='GET')return J(200,[...D.ideas].sort((a,c)=>c.votes-a.votes||a.id-c.id).map(shape));if(!str(b.title,3,80))return E(400,'Use 3 to 80 characters');if(D.ideas.some(t=>t.title.toLowerCase()===b.title.trim().toLowerCase()))return E(409,'Already suggested');x={id:D.ideas.length+1,title:b.title.trim(),votes:0,done:false,w:[]};D.ideas.push(x);return J(201,shape(x))}
if(g=p.match(/^\/api\/ideas\/(\d+)\/(vote|done)$/)){x=D.ideas.find(t=>t.id==g[1]);if(!x)return E(404,'Unknown idea');if(g[2]==='done')x.done=true;else{if(!str(b.voter,1,40))return E(400,'Please enter your name');const w=b.voter.trim().toLowerCase();if(x.done)return E(409,'Already done');if(x.w.includes(w))return E(409,'You already voted');x.w.push(w);x.votes++}return J(200,shape(x))}
return E(404,'Not found')}
window.fetch=async(u,o={})=>{const s=String(u&&u.url||u),i=s.indexOf('/api/');let b={};try{b=JSON.parse(o.body||'{}')}catch(e){}await new Promise(r=>setTimeout(r,60));return i<0?E(404,'Not found'):go((o.method||'GET').toUpperCase(),s.slice(i).split('?')[0].replace(/(.)\/$/,'$1'),JSON.parse(JSON.stringify(b)))}})()</script>"""

def main():
    tasks, only = sys.argv[1].split(","), sys.argv[2].split(",") if len(sys.argv) > 2 else None
    runs = json.loads((HERE / "results.json").read_text(encoding="utf-8")); rng, key, out = random.SystemRandom(), {}, []
    for t in tasks:
        pages = []
        for arm in sorted({r["arm"] for r in runs if r["task"] == t and (not only or r["arm"] in only)}):
            ok = sorted(r["rep"] for r in runs if r["task"] == t and r["arm"] == arm and r["status"] == "ok" and len(r["made"]) == 2)
            if not ok: print("no finished page:", t, arm); continue
            k = f"{t}/{ok[0]}/{arm}"; code = secrets.token_hex(3); key[code] = k
            html = clean((HERE / "apps" / k / "index.html").read_text(encoding="utf-8"))
            at = html.index("<script>(()=>{const m=new Map")
            pages.append({"id": code, "img": picture(HERE / "shots" / f"{k.replace('/', '_')}_desktop.png"), "html": html[:at] + MOCK + html[at:]})
        rng.shuffle(pages); out.append({"name": NAMES[t], "app": True, "ask": BRIEFS[t].split("\n\n")[0], "pages": pages})
    data = json.dumps(out, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\u0021--")
    page = (HERE.parent / "frontend_pick" / "vote_template.html").read_text(encoding="utf-8").replace("__STORE__", secrets.token_hex(4)).replace("__DATA__", data)
    (HERE / "vote.html").write_text(page, encoding="utf-8"); (HERE / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8"); print(len(key), "pages", len(page) // 1024, "KB")
if __name__ == "__main__": main()
