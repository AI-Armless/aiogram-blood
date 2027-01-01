"""Differential test of the Bot API layer: random objects go through Python aiogram and the port."""
import asyncio, datetime, json, os, random, subprocess, sys
import aiogram.types as T, aiogram.methods as M
from aiogram import Bot
from aiogram.client.default import Default, DefaultBotProperties
H = os.path.dirname(os.path.abspath(__file__)); D = json.load(open(os.path.join(H, "api.json")))
TY = {t["name"]: t for t in D["types"]}; UN = {u["name"]: u for u in D["unions"]}
R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1); N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
WORDS = ["a", "", "привет", "😀 x", 'q"uo\\te', "line\nbreak", "<b>&amp;</b>", "tab\t", "\u2028", "0", "null"]

def val(t, depth, p):
    k = t["k"]
    if "lit" in t: return t["lit"]
    if k == "bool": return R.random() < .5
    if k == "i64": return R.choice([0, 1, -1, 7, -1001234567890, 2**52, R.randrange(10**6)])
    if k == "f64": return R.choice([0.0, 1.5, -3.25, 55.751244, 1e-7, 100.0])
    if k == "str": return R.choice(WORDS)
    if k == "datetime": return R.choice([1, 1700000000, R.randrange(1, 2 * 10**9)])
    if k == "inputfile": return None
    if k == "obj": return obj(TY[t["n"]], depth + 1, p)
    if k == "union":
        u = t["n"]
        if u == "ChatIdUnion": return R.choice([5, -100777, "@name"])
        if u == "DateTimeUnion": return 1700000123
        if u == "InputFileUnion": return R.choice(["file_id", "https://e.x/a.png"])
        ms = UN[u]["members"]
        if depth > 5: ms = [m for m in ms if m["k"] == "str"] or ms
        m = R.choice(ms); return val(m, depth + 1, p)
    if k == "list": return [val(t["of"], depth + 1, p) for _ in range(R.randrange(0, 3) if depth < 6 else 0)]
    if k in ("opt", "def"): return val(t["of"], depth, p)
def has_file(t): return t["k"] == "inputfile" or ("of" in t and has_file(t["of"]))
def obj(m, depth, p):
    o = {}
    for f in m["fields"]:
        if has_file(f["t"]): continue
        if f["d"] is not None and "lit" not in f["t"] and R.random() > p / (1 + depth * .7): continue
        o[f["wire"]] = val(f["t"], depth, p)
    return o

def clean(v):  # drop None; the port leaves unresolved defaults out as null
    if isinstance(v, dict): return {k: clean(x) for k, x in v.items() if x is not None and not isinstance(x, Default)}
    if isinstance(v, list): return [clean(x) for x in v]
    return v
def num(v):  # 1.0 and 1 are the same JSON number
    if isinstance(v, dict): return {k: num(x) for k, x in v.items()}
    if isinstance(v, list): return [num(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2**53 else v

jobs, want = [], []
def dump(o): return json.loads(json.dumps(clean(o.model_dump(by_alias=True, mode="python", warnings=False)), default=enc))
def enc(o):
    if isinstance(o, datetime.datetime): return round(o.timestamp())
    raise TypeError(type(o))
async def main():
    bot = Bot("42:TEST", default=DefaultBotProperties(parse_mode="HTML", protect_content=True, link_preview_prefer_small_media=True, link_preview_show_above_text=True))
    skipped = 0
    for t in D["types"]:
        for _ in range(N):
            o = obj(t, 0, R.choice([.15, .5, 1]))
            try: w = dump(getattr(T, t["name"]).model_validate(o))
            except Exception as e: w = None; skipped += 1; err = e
            jobs.append({"op": "type", "name": t["name"], "text": json.dumps(o, ensure_ascii=False)}); want.append(w)
    for m in D["methods"]:
        for _ in range(N):
            o = obj(m, 0, R.choice([.15, .5, 1]))
            try:
                x = getattr(M, m["name"]).model_validate(o)
                fields = {}
                for k, v in x.model_dump(warnings=False).items():
                    v = bot.session.prepare_value(v, bot=bot, files={})
                    if v: fields[k] = v
                w = [m["api"], fields]
            except Exception as e: w = None; skipped += 1
            jobs.append({"op": "method", "name": m["name"], "text": json.dumps(o, ensure_ascii=False)}); want.append(w)
    exe = os.environ.get("DIFFHOST", os.path.join(H, "..", "target", "diffhost"))
    got = subprocess.run([exe], input="\n".join(map(json.dumps, jobs)) + "\n", capture_output=True, text=True)
    if got.returncode: print("exit", got.returncode, got.stderr[-2000:])
    lines = got.stdout.split("\n"); bad = {}; both_refuse = 0
    def js(s):
        try: return num(json.loads(s))
        except Exception: return s
    for j, w, g in zip(jobs, want, lines):
        ok = False
        if w is None:
            ok = g.startswith("!"); both_refuse += ok
        elif not g.startswith("!"):
            if j["op"] == "type": ok = num(w) == num(clean(json.loads(g)))
            else:
                name, fs = json.loads(g)
                ok = name == w[0] and {k: js(v) for k, v in fs} == {k: js(v) for k, v in w[1].items()} and [k for k, _ in fs] == list(w[1])
        if not ok: bad.setdefault(j["op"] + " " + j["name"], []).append((j["text"][:600], json.dumps(w, ensure_ascii=False)[:600], g[:600]))
    print(f"{len(jobs)} cases, {len(jobs) - sum(map(len, bad.values()))} equal ({both_refuse} refused by both), {sum(map(len, bad.values()))} differ in {len(bad)} names; answered {len(lines) - 1}")
    for k, v in list(bad.items())[:int(os.environ.get("SHOW", 6))]: print("--", k, len(v)); print("  in  ", v[0][0]); print("  want", v[0][1]); print("  got ", v[0][2])
    return bool(bad) or len(lines) - 1 != len(jobs)
sys.exit(asyncio.run(main()))
