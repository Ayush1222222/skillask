"""Public SkillsBench runs -> data.js. Usage: python -I make_data.py <folder with the csv files and tasks.json> jobs.txt"""
import json, sys, re
from pathlib import Path
import numpy as np, pandas as pd
src = Path(sys.argv[1]); here = Path(__file__).resolve().parent
d = pd.read_csv(src/'normalized_trials.csv'); d = d[d.included_in_standard == True].copy()
d['r'] = d.reward_float.fillna(0)                       # a run without a score is a time-out, counted as failed
meta = {t['title']: t for t in json.load(open(src/'tasks.json', encoding='utf-8'))}
stat = pd.read_csv(src/'task_static_features_87.csv').set_index('task')
KIND = {'software-engineering':'Software','office-white-collar':'Office work','natural-science':'Science','industrial-physical-systems':'Machines and engineering',
 'media-content-production':'Media','finance-economics':'Finance','mathematics-or-formal-reasoning':'Maths and logic','cybersecurity':'Security'}
LEAK = {'earthquake-plate-calculation','protein-expression-analysis','flood-risk-analysis'}   # arXiv 2611.33943, table II
TOOL = {'claude-code':'Claude Code','codex':'Codex','gemini-cli':'Gemini CLI','openhands':'OpenHands'}
NAMES = {'claude-opus-4-7':'Opus 4.7','claude-sonnet-4-6':'Sonnet 4.6','deepseek-v4-flash':'DeepSeek V4 Flash','deepseek-v4-pro':'DeepSeek V4 Pro','gemini-3.1-flash-lite':'Gemini 3.1 Flash-Lite',
 'gemini-3.1-pro':'Gemini 3.1 Pro','glm-5.1':'GLM 5.1','gpt-5.4-mini':'GPT-5.4 mini','gpt-5.5':'GPT-5.5','grok-4.3':'Grok 4.3','kimi-k2.6':'Kimi K2.6','minimax-m2.7':'MiniMax M2.7','qwen3.6-plus':'Qwen3.6 Plus'}
def label(cfg):
    v, h, m = cfg.split('|')
    if v == 'v1.0':
        for t in ('Claude Code', 'Gemini CLI', 'Codex'):
            if m.startswith(t): return m[len(t):].strip(), t, 1
    return NAMES[m], TOOL[h], 2
n = d.groupby('config_id').task.nunique(); keep = n[n >= 40].index; dropped = sorted(n[n < 40].index)
d = d[d.config_id.isin(keep)]
runs = {}
for (c, t, m), g in d.groupby(['config_id', 'task', 'normalized_mode']): runs.setdefault((c, t), {})[m] = g.r.round(3).tolist()
runs = {k: v for k, v in runs.items() if len(v) == 2}
rng = np.random.default_rng(7); R = 20000
perm = {}
for k, v in runs.items():                                # shuffle "with" and "without" inside each cell
    x = np.array(v['with'] + v['without']); a = len(v['with'])
    o = np.argsort(rng.random((R, len(x))), axis=1); s = x[o]
    perm[k] = (s[:, :a].mean(1) - s[:, a:].mean(1)).astype('f4')
gain = {k: np.mean(v['with']) - np.mean(v['without']) for k, v in runs.items()}
def summary(keys):
    g = np.array([gain[k] for k in keys]); p0 = np.mean([perm[k] for k in keys], axis=0); obs = g.mean()
    return dict(n=len({k[1] for k in keys}), wo=round(100*np.mean([np.mean(runs[k]['without']) for k in keys]), 1), w=round(100*np.mean([np.mean(runs[k]['with']) for k in keys]), 1),
                p=float((1 + (np.abs(p0) >= abs(obs) - 1e-6).sum())/(R + 1)))
def judge(items):                                        # Benjamini-Hochberg, 10% false alarms, inside one family
    s = sorted(items, key=lambda x: x['p']); cut = 0
    for i, x in enumerate(s, 1):
        if x['p'] <= .1*i/len(s): cut = i
    for i, x in enumerate(s, 1): x['v'] = (1 if x['w'] > x['wo'] else -1) if i <= cut else 0; x.pop('p')
cfgs = sorted(keep, key=lambda c: (label(c)[2], label(c)[1], label(c)[0]))
setups = [dict(zip(('model', 'tool', 'batch'), label(c))) for c in cfgs]
kind = {t: KIND[meta[t]['category']] for _, t in runs}; kinds = sorted(set(kind.values()))
desc = dict(l.rstrip("\n").split("|", 1) for l in open(sys.argv[2], encoding="utf-8"))
tasks = sorted(kind)
K = [dict(kind=k, **summary([x for x in runs if kind[x[1]] == k])) for k in kinds]; judge(K)
KS = [dict(kind=k, s=i, **summary(q)) for k in ['All jobs'] + kinds for i, c in enumerate(cfgs) if (q := [x for x in runs if x[0] == c and (k == 'All jobs' or kind[x[1]] == k)])]
judge([x for x in KS if x['kind'] == 'All jobs']); judge([x for x in KS if x['kind'] != 'All jobs'])
T = [dict(id=t, kind=kind[t], about=desc[t], skills=[s for s in str(stat.skill_names.get(t, '')).split(';') if s and s != 'nan'], leak=t in LEAK,
          **summary([x for x in runs if x[1] == t]), runs=[[i, runs[(c, t)]['without'], runs[(c, t)]['with']] for i, c in enumerate(cfgs) if (c, t) in runs]) for t in tasks]
judge(T)
everything = summary(list(runs)); everything.pop('p')
out = dict(total=everything, trials=sum(len(v['with']) + len(v['without']) for v in runs.values()), cells=dict(up=sum(g > 1e-9 for g in gain.values()), same=sum(abs(g) <= 1e-9 for g in gain.values()), down=sum(g < -1e-9 for g in gain.values())), setups=setups, kinds=K, kindSetup=KS, tasks=T)
(here.parent/'data.js').write_text('window.DATA=' + json.dumps(out, ensure_ascii=False, separators=(',', ':'), default=int) + ';\n', encoding='utf-8')
print('dropped', dropped); print(out['total'], out['trials'], out['cells'], len(setups)); print(pd.DataFrame(K).to_string())
print(pd.DataFrame([x for x in KS if x['kind'] == 'All jobs']).assign(name=lambda x: [setups[i]['model']+' / '+setups[i]['tool'] for i in x.s]).to_string())
print('jobs', pd.Series([t['v'] for t in T]).value_counts().to_dict(), 'kind x setup', pd.Series([x['v'] for x in KS if x['kind'] != 'All jobs']).value_counts().to_dict())
