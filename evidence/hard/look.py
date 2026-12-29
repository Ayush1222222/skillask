"""Per-data-set results and what the wrong leaflet answers were. Reads files only."""
import json
from pathlib import Path
H=Path(__file__).parent; L=lambda n:json.loads((H/n).read_text(encoding='utf-8'))
g,k,m=L('main_graded.json'),L('main_key.json'),L('main.json')
for f in('sensor','leaflets'):
    for s in'ABCDE': print(f,s,[(r['right'],r['missing'],r['status']) for sd in(1,2,3,4) for r in g if r['family']==f and r['style']==s and r['seed']==sd])
for r in sorted(g,key=lambda r:r['key']):
    if r['family']=='leaflets' and r['right']<6:
        t=k[f"leaflets/hard/{r['seed']}"]; print(r['key'],{n:(r['given'].get(n),t['truth'][n]) for n in t['truth']})
