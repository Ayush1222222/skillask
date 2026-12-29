"""Old against new router on the frozen exam, message by message. Totals only."""
import json
from collections import Counter
from math import comb
for s in (31,300,3000):
    o,n=(json.load(open(f'exam_{a}_{s}.json')) for a in('old','new')); ok=lambda r:r['got'][:1]==[r['want']]
    up=sum(ok(b) and not ok(a) for a,b in zip(o,n) if a['want']); dn=sum(ok(a) and not ok(b) for a,b in zip(o,n) if a['want']); m=up+dn
    p=min(1,2*sum(comb(m,i) for i in range(min(up,dn)+1))/2**m) if m else 1
    print(s,'better',up,'worse',dn,'p',round(p,3),'| first choice right',sum(r['top'][:1]==[r['want']] for r in n if r['want']),'| unneeded, old by kind',dict(Counter(r['kind'] for r in o if not r['want'] and r['got'])),'new',dict(Counter(r['kind'] for r in n if not r['want'] and r['got'])),'| steps fired',sum(r['steps'] for r in n))
