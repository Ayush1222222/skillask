"""Runs the saved shop programs with 4 tills x 3 sales at once and logs what really happens. Programs are not edited."""
import json,subprocess,sys,tempfile,time,os
from pathlib import Path
R=Path(__file__).resolve().parents[3]/'evidence/reliable'; OUT=Path(sys.argv[1]); PY=sys.executable
HOOK='''
import sys,time,os
_l=os.environ["REC_LOG"]; _b=False
def _h(e,a):
    global _b
    if _b: return
    if e in("open","os.rename","msvcrt.locking"):
        s=" ".join(str(x) for x in a[:3])
        if e=="msvcrt.locking" or "stock" in os.path.basename(str(a[0])) or (e=="os.rename"):
            if ".py" in s: return
            _b=True
            with open(_l,"a") as f: f.write(f"{time.time()}|{e}|{s}\\n")
            _b=False
sys.addaudithook(_h)
'''
def one(code,slow):
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        d=Path(d); ws=d/'shop'; ws.mkdir(); (ws/'stock.py').write_text(code,encoding='utf-8'); (ws/'stock.json').write_text('{"apples": 500, "pears": 40}')
        h=d/'hook'; h.mkdir(); late=''
        if slow:
            sys.path.insert(0,str(R)); import holdtests; late=holdtests.LATE
        (h/'sitecustomize.py').write_text(late+HOOK)
        procs=[]; t0=time.time()
        for i in range(12):
            e={k:v for k,v in os.environ.items() if 'KEY' not in k and 'TOKEN' not in k}; e.update(PYTHONPATH=str(h),REC_LOG=str(d/f'{i}.log'))
            procs.append((time.time()-t0,subprocess.Popen([PY,'stock.py','take','apples','1'],cwd=ws,env=e,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)))
        end={}
        while len(end)<12:
            for i,(s,p) in enumerate(procs):
                if i not in end and p.poll() is not None: end[i]=time.time()-t0
            if time.time()-t0>50: [p.kill() for _,p in procs]
            time.sleep(.002)
        sales=[]
        for i,(s,p) in enumerate(procs):
            o=p.stdout.read().strip(); lg=d/f'{i}.log'; ev=[]
            if lg.exists():
                for l in lg.read_text().splitlines():
                    t,k,a=l.split('|',2); ev.append([round(float(t)-t0,4),k,a.replace(str(ws),'').replace(str(d),'')[:90]])
            sales.append(dict(till=i%4+1,start=round(s,4),end=round(end[i],4),code=p.returncode,out=o[-160:].replace(str(d),''),events=ev))
        left=json.loads((ws/'stock.json').read_text())['apples']
    ok=sum(x['code']==0 for x in sales); return dict(ok=ok,left=left,lost=left-(500-ok),sales=sales)
res=[]
for f,arm in(('bare','bare-none'),('chain2','asked-sonnet')):
    for r in json.load(open(R/(f+'.json'),encoding='utf-8')):
        if r['job']=='stock' and r['arm']==arm:
            for slow in(False,True):
                x=one(r['files']['stock.py'],slow); res.append(dict(key=r['key'],slow=slow,**x)); bad=[s['out'].splitlines()[-1][:110] for s in x['sales'] if s['code']]
                print(r['key'],'slow' if slow else 'plain','ok',x['ok'],'left',x['left'],'lost',x['lost'],set(bad))
(OUT/'recording.json').write_text(json.dumps(res))
