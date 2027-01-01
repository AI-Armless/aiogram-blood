"""Shortcuts such as `message.answer`: Python's request against the port's, on random events."""
import collections, json, os, subprocess, sys
sys.argv = [sys.argv[0], "0", *sys.argv[1:]]
H = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(H, "diff_api.py")).read().rsplit("asyncio.run(main())", 1)[0]; exec(src)
S = json.load(open(os.path.join(H, "shortcuts.json"))); API = {m["api"]: m for m in D["methods"]}
async def main():
    bot = Bot("42:TEST", default=DefaultBotProperties(parse_mode="HTML", protect_content=True, link_preview_prefer_small_media=True, link_preview_show_above_text=True))
    jobs, want = [], []
    for owner, al in S.items():
        for name, a in al.items():
            m = API[a["method"]]
            for _ in range(int(os.environ.get("N", 30))):
                o = obj(TY[owner], 0, R.choice([.05, .2, .6, 1])); args = {f["name"]: val(f["t"], 1, .3) for f in m["fields"] if f["d"] is None and f["name"] not in a["fill"]}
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
    for j, w, g in zip(jobs, want, out):
        if isinstance(w, str): ok = g == w; refused += ok
        elif g.startswith("!"): ok = False
        else: n, fs = json.loads(g); ok = n == w[0] and {k: js(v) for k, v in fs} == {k: js(v) for k, v in w[1].items()}
        if not ok: bad[j["name"]].append((j["text"][:500], json.dumps(w, ensure_ascii=False)[:600], g[:600]))
    print(len(jobs), "cases of", len({j["name"] for j in jobs}), "shortcuts,", sum(map(len, bad.values())), "differ in", len(bad), f"({refused} refused by both with the same text)")
    for k, v in list(bad.items())[:int(os.environ.get("SHOW", 5))]: print("--", k, len(v)); print("  in  ", v[0][0]); print("  want", v[0][1]); print("  got ", v[0][2])
asyncio.run(main())
