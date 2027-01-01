"""Shortcuts such as `message.answer`: Python's request against the port's, on random events and arguments.

The arguments of the port (names, order, which are required) are compared with Python's signature too."""
import collections, inspect, json, os, re, subprocess, sys
sys.argv = [sys.argv[0], "0", *sys.argv[1:]]
H = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(H, "diff_api.py")).read().rsplit("sys.exit(asyncio.run(main()))", 1)[0]; exec(src)
S = json.load(open(os.path.join(H, "shortcuts.json"))); API = {m["api"]: m for m in D["methods"]}
def signatures():
    bad = n = 0
    for owner, al in S.items():
        src = open(os.path.join(H, "..", "aiogram", "src", "types", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", owner).lower() + "_shortcuts.blood")).read()
        for name in al:
            head = re.search(r"^pub fn " + owner + r"\.(?:r#)?" + name + r"\(m: " + owner + r"(.*)\) -> aiogram", src, re.M)[1]
            got = [(k, False) for k in re.findall(r", move (?:r#)?(\w+): ", head) if k != "extra"]
            if opts := re.search(r"move extra: (\w+) = ", head): got += [(k, True) for k in re.findall(r"^    pub (?:r#)?(\w+): .* = ", re.search(r"^pub struct " + opts[1] + r" \{\n(.*?)^\}", src, re.M | re.S)[1], re.M)]
            want = [(k, p.default is not p.empty) for k, p in inspect.signature(getattr(getattr(T, owner), name)).parameters.items() if k != "self" and p.kind is not p.VAR_KEYWORD]
            n += 1
            if got != want: bad += 1; print("-- signature", owner, name, [x for x in want if x not in got], [x for x in got if x not in want])
    print(n, "signatures,", bad, "differ"); return bad
def given(f):
    if f["d"] is None: return True
    return not has_file(f["t"]) and R.random() < .35
def argument(f):
    if f["d"] is not None and f["t"]["k"] in ("opt", "def") and R.random() < .1: return None
    return val(f["t"], 3, .3)
async def main():
    wrong = signatures()
    bot = Bot("42:TEST", default=DefaultBotProperties(parse_mode="HTML", protect_content=True, link_preview_prefer_small_media=True, link_preview_show_above_text=True))
    jobs, want = [], []
    for owner, al in S.items():
        for name, a in al.items():
            m = API[a["method"]]
            for _ in range(int(os.environ.get("N", 30))):
                o = obj(TY[owner], 0, R.choice([.05, .2, .6, 1])); args = {f["name"]: argument(f) for f in m["fields"] if f["name"] not in a["fill"] and f["name"] not in a["ignore"] and given(f)}
                try:
                    x = getattr(getattr(T, owner).model_validate(o), name)(**args); fs = {}
                    for k, v in x.model_dump(warnings=False).items():
                        v = bot.session.prepare_value(v, bot=bot, files={})
                        if v: fs[k] = v
                    w = [m["api"], fs]
                except AssertionError as e: w = "!misuse " + str(e)
                except Exception as e: continue
                jobs.append({"op": "shortcut", "name": f"{owner}.{name}", "text": json.dumps(o), "args": args}); want.append(w)
    out = subprocess.run([os.path.join(H, "..", "target", "diffhost")], input="\n".join(map(json.dumps, jobs)) + "\n", capture_output=True, text=True).stdout.split("\n")
    def js(s):
        try: return num(json.loads(s))
        except Exception: return s
    bad = collections.defaultdict(list); refused = 0
    if os.environ.get("BREAK"):  # proves that a difference is noticed
        i = next(i for i, g in enumerate(out) if g.startswith("[")); n, fs = json.loads(out[i]); fs[0][1] += "x"; out[i] = json.dumps([n, fs])
    for j, w, g in zip(jobs, want, out):
        if isinstance(w, str): ok = g == w; refused += ok
        elif g.startswith("!"): ok = False
        else: n, fs = json.loads(g); ok = n == w[0] and {k: js(v) for k, v in fs} == {k: js(v) for k, v in w[1].items()}
        if not ok: bad[j["name"]].append((j["text"][:500], json.dumps(w, ensure_ascii=False)[:600], g[:600]))
    print(len(jobs), "cases of", len({j["name"] for j in jobs}), "shortcuts,", sum(map(len, bad.values())), "differ in", len(bad), f"({refused} refused by both with the same text)")
    for k, v in list(bad.items())[:int(os.environ.get("SHOW", 5))]: print("--", k, len(v)); print("  in  ", v[0][0]); print("  want", v[0][1]); print("  got ", v[0][2])
    return bool(bad or wrong)
sys.exit(asyncio.run(main()))
