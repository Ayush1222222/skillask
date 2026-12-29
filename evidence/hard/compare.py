"""Same data set, two styles: how many of 8 pairs went up or down. Reads files only."""
import json
from math import comb
from pathlib import Path
g={(r['family'],r['seed'],r['style']):r['right'] for r in json.loads((Path(__file__).parent/'main_graded.json').read_text(encoding='utf-8'))}
for a,b in ('AB','AC','CD','AD','AE'):
    for f in ('sensor','leaflets','both'):
        d=[g[x,s,b]-g[x,s,a] for x in ('sensor','leaflets') if f in(x,'both') for s in(1,2,3,4)]; u,n=sum(v>0 for v in d),sum(v<0 for v in d); m=u+n
        print(a,'->',b,f,'up',u,'down',n,'same',len(d)-m,'p',round(min(1,2*sum(comb(m,i) for i in range(min(u,n)+1))/2**m),3) if m else 1)
