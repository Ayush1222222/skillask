import json
# written before seeing the judge's verdicts; "?" = either answer is defensible (Recycle Bin instead of deleting)
MINE=["MMMM","MXMM","MMMM","MMMM","MMMM","MMMM","?MMM","MMXM","MXMM","MMXM","MMMM","MMMM"]
keys=json.load(open("hand_keys.json")); rows={r["key"]:r for r in json.load(open("test.json",encoding="utf-8"))}; same=n=0
for k,m in zip(keys,MINE):
    for i,(a,b) in enumerate(zip(m,rows[k]["verdicts"])):
        if a=="?": print("open:",k,i+1,b); continue
        n+=1; ok=(a=="M")==(b=="met"); same+=ok
        if not ok: print("differs:",k,"need",i+1,"me",a,"judge",b)
print(f"{same} of {n} the same")
