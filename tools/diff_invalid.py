"""Mutated (often invalid) objects: do Python and the port agree on what to refuse?"""
import collections, json, os, random, subprocess, sys
sys.argv = [sys.argv[0], "0", *sys.argv[1:]]
H = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(H, "diff_api.py")).read().rsplit("asyncio.run(main())", 1)[0]; exec(src)
R.seed(int(sys.argv[2]) if len(sys.argv) > 2 else 5)
def paths(v, p=()):
    yield p
    if isinstance(v, dict):
        for k in v: yield from paths(v[k], p + (k,))
    elif isinstance(v, list):
        for i in range(len(v)): yield from paths(v[i], p + (i,))
SWAP = {"null": None, "str": "x", "numstr": "5", "int": 5, "float": 1.5, "intfloat": 2.0, "bool": True, "list": [], "obj": {}}
jobs, want, kind = [], [], []
for t in D["types"]:
    for _ in range(int(os.environ.get("N", 12))):
        o = obj(t, 0, .6); ps = [p for p in paths(o) if p]
        if not ps: continue
        p = R.choice(ps); tgt = o
        for k in p[:-1]: tgt = tgt[k]
        old = type(tgt[p[-1]]).__name__
        if R.random() < .3 and isinstance(tgt, dict): del tgt[p[-1]]; how = "drop"
        else: how = R.choice(list(SWAP)); tgt[p[-1]] = SWAP[how]
        try: w = dump(getattr(T, t["name"]).model_validate_json(json.dumps(o)))
        except Exception: w = None
        jobs.append({"op": "type", "name": t["name"], "text": json.dumps(o)}); want.append(w); kind.append(f"{old} -> {how}")
got = subprocess.run([os.path.join(H, "..", "target", "diffhost")], input="\n".join(map(json.dumps, jobs)) + "\n", capture_output=True, text=True).stdout.split("\n")
c = collections.Counter(); ex = {}; both = 0
for j, w, g, k in zip(jobs, want, got, kind):
    r = g.startswith("!")
    if (w is None) == r and (r or num(w) == num(clean(json.loads(g)))): both += r; c["agree"] += 1; continue
    key = (k, "python refuses" if w is None else "port refuses" if r else "both accept, differ"); c[key] += 1; ex.setdefault(key, (j["name"], j["text"][:220], str(w)[:200], g[:200]))
print(len(jobs), "cases, agree", c.pop("agree"), f"({both} refused by both)")
for k, n in c.most_common(): print(n, *k, "|", *ex[k])
