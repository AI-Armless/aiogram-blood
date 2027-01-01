"""Mutated (often invalid) objects: does `types.validate` convert and refuse what pydantic does, with the same errors?

    python tools/diff_invalid.py [SEED]      N=cases per type (12), SHOW=differences shown, CUT=characters of each, HOST target/diffhost
    BREAK=1 changes one digit or letter of some answers of the port, to see the test fail

Compared: the object after the conversions, and the whole text of every error. Also what the strict decoder says: it may
refuse more than Python, never less.
"""
import collections, json, os, random, re, subprocess, sys
SEED = int(sys.argv[1]) if len(sys.argv) > 1 else 5
sys.argv = [sys.argv[0], "0", str(SEED)]
H = os.path.dirname(os.path.abspath(__file__)); src = open(os.path.join(H, "diff_api.py")).read().rsplit("sys.exit(asyncio.run(main()))", 1)[0]; exec(src)
import pydantic
from aiogram.methods.base import Response
R.seed(SEED)
def paths(v, p=()):
    yield p
    if isinstance(v, dict):
        for k in v: yield from paths(v[k], p + (k,))
    elif isinstance(v, list):
        for i in range(len(v)): yield from paths(v[i], p + (i,))
NUMS = ["5", "-5", "+5", "5.", "5.0", ".5", "1_0", "1__0", "_1", "1_", "0x1", "1e3", " 5", "5 ", "\u00a05", "", " ", "5.01", "--5", "\u0663", "00012", "9223372036854775807", "9223372036854775808", "1.5", "nan", "-inf", "1_0.5", "1E3", "TRUE", " true", "on", "No", "t", "2",
        "x", "привет", "20000000001", "-20000000001", "20000000000.5", "-20000000000.25", "1700000000499.5", "99999999999999999999", "99999999999999999"]
DATES = ["2020-01-01", "2020-01-01T00:00", "2020-01-01 00:00:01", "2020-01-01T00:00:01Z", "2020-01-01T00:00:01.123456+03:00", "2020-01-01T00:00:01.1234567Z", "2020-01-01T00:00:01+0300", "2020-02-30", "2020-02-29", "2100-02-29", "2020-1-1", "2020-13-01", "2020-01-32", "2020/01/01", "20x0-01-01",
         "2020-0x-01", "2020-01-x1", "2020-01-01T25:00", " 2020-01-01", "2020-01-01_00:00:00", "2020-01-01T00:00:60Z", "2020-01-01T00", "2020-01-01T00:00:01+24:00", "2020-01-01T00:00:01z", "2020-01-01T00:00:01.", "2020-01-01T12:30:01,5-03:30", "0001-01-01", "0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z", "9999-12-31T23:59:59.75Z", "2603-10-11T11:33:20.5Z", "1336-03-23T12:26:39.5Z", "1336-03-23T12:26:40Z", "2020-00-01x", "2020-01-01T00:00:01 Z", "2020-01-01T00:0x"]
SWAP = {"null": lambda: None, "str": lambda: R.choice(["x", "", "привет 😀 '\"" + "ы" * R.randrange(40)]), "numstr": lambda: R.choice(NUMS), "date": lambda: R.choice(DATES), "int": lambda: R.choice([5, 0, 1, 2, -1, 2**63 - 1, 2**63, 10**20, -10**20, 20000000000, 20000000001, 253402300800, -62135596801, 1700000000500, 253402300799000, 253402300800000, -62135596800000, -62135596801000, -99999999999999999]),
        "float": lambda: R.choice([1.5, -0.5, 1e-7, 1e30, 1700000000.25, 1700000001500.0, 1700000000499.5, 20000000000.5, -20000000000.5, 20000000000.0, 2534023007990005.5]), "intfloat": lambda: R.choice([2.0, 0.0, 1.0, 1e18, -7.0]), "bool": lambda: R.random() < .5, "list": lambda: R.choice([[], [1], [None, "a"]]), "obj": lambda: R.choice([{}, {"type": "x"}, {"a": [1, {"b": None}]}])}
def beyond(v):
    """Values Python takes and the port doesn't: see PARITY.md."""
    if isinstance(v, dict): return any(map(beyond, v.values()))
    if isinstance(v, list): return any(map(beyond, v))
    if isinstance(v, datetime.timedelta): return True  # JSON of the port has no durations
    return isinstance(v, int) and not isinstance(v, bool) and abs(v) >= 2**63 or isinstance(v, float) and (v != v or abs(v) == float("inf"))
# Why a duration is wrong is the only text that isn't compared.
def sketch(e): return [f"{x['type']} {x['loc']!r}" for x in e.errors(include_url=False, include_input=False, include_context=False)], re.sub(r"Input should be a valid (?:timedelta|duration)[^[]*", "Input should be a valid timedelta ", str(e))
def without_extras(m):
    """The port's objects hold known fields only."""
    if isinstance(m, pydantic.BaseModel):
        if m.__pydantic_extra__: m.__pydantic_extra__.clear()
        for k in type(m).model_fields: without_extras(getattr(m, k))
    elif isinstance(m, list): [without_extras(x) for x in m]
def enc(o):
    if isinstance(o, datetime.datetime): return round((o if o.tzinfo else o.replace(tzinfo=datetime.timezone.utc)).timestamp())
    raise TypeError(type(o))
jobs, want, kind = [], [], []
def huge(v):
    if isinstance(v, (dict, list)): return any(map(huge, v.values() if isinstance(v, dict) else v))
    return isinstance(v, int) and not -2**63 <= v < 2**63 or isinstance(v, str) and v in ("9223372036854775808", "99999999999999999999", "nan", "-inf")
def ask(op, name, o, model, how):
    try: w = model.model_validate(o) if op == "validate" else model.model_validate_json(json.dumps(o))
    except pydantic.ValidationError as e:
        if huge(o): return  # one error more for the number that the port can't hold
        w = sketch(e)
    else:
        if op == "validate": without_extras(w)
        try: d = w.model_dump(by_alias=True, mode="python", warnings=False)
        except Exception: return
        if beyond(d): return
        w = clean(json.loads(json.dumps(clean(d), default=enc))) if op == "validate" else None
    for o_ in ([op, "type"] if op == "validate" else [op]):
        jobs.append({"op": o_, "name": name, "text": json.dumps(o, ensure_ascii=R.random() < .5)}); want.append(w); kind.append(how)
def mutate(o, times):
    how = []
    for _ in range(times):
        ps = [p for p in paths(o) if p]
        if not ps: break
        p = R.choice(ps); tgt = o
        for k in p[:-1]: tgt = tgt[k]
        old = type(tgt[p[-1]]).__name__
        if R.random() < .3 and isinstance(tgt, dict): del tgt[p[-1]]; h = "drop"
        else: h = R.choice(list(SWAP)); tgt[p[-1]] = SWAP[h]()
        how.append(f"{old} -> {h}")
    return ", ".join(how)
for t in D["types"]:
    for _ in range(int(os.environ.get("N", 12))):
        o = obj(t, 0, R.choice([.2, .6, 1])); how = mutate(o, R.choice([0, 1, 1, 1, 2, 4]))
        ask("validate", t["name"], o, getattr(T, t["name"]), how)
for m in D["methods"]:
    for _ in range(int(os.environ.get("N", 12)) // 3 + 1):
        o = {"ok": True, "result": val(m["returns"] if m["returns"]["n" if "n" in m["returns"] else "k"] != "?Message|bool" else {"k": "obj", "n": "Message"}, 0, .6)}
        if R.random() < .3: o = {"ok": False, "description": "x", "error_code": 400, "parameters": {"retry_after": 5}}
        o = {"a": o}; how = mutate(o, R.choice([1, 1, 2, 3])); o = o.get("a")
        ask("response", m["api"], o, Response[getattr(M, m["name"]).__returning__], how)
got = subprocess.run([os.environ.get("DIFFHOST", os.path.join(H, "..", "target", "diffhost"))], input="\n".join(map(json.dumps, jobs)) + "\n", capture_output=True, text=True).stdout.split("\n")[:-1]
if os.environ.get("BREAK"):
    for i in range(0, len(got), 97):
        n = next((n for n in range(len(got[i]) // 2, len(got[i])) if got[i][n].isdigit()), None)
        if n: got[i] = got[i][:n] + str((int(got[i][n]) + 1) % 10) + got[i][n + 1:]
c = collections.Counter(); ex = {}; strict = collections.Counter()
for j, w, g, k in zip(jobs, want, got, kind):
    refused = isinstance(w, tuple)
    if j["op"] == "type":
        strict["both refuse" if refused and g[:1] == "!" else "both take" if not refused and g[:1] != "!" and num(w) == num(clean(json.loads(g))) else "only the port refuses" if not refused and g[:1] == "!" else "constants not checked" if refused and all("literal_error" in x for x in w[0]) else "WRONG"] += 1
        if strict["WRONG"] and ("WRONG", "strict") not in ex: ex["WRONG", "strict"] = (j, w, g)
        continue
    if refused: ok = g[:1] == "!" and json.loads(g[1:]) == [w[0], w[1]]; c["refused by both"] += ok
    else: ok = g[:1] != "!" and (j["op"] == "response" or num(w) == num(clean(json.loads(g)))); c["taken by both"] += ok
    if not ok: key = ("refused" if refused else "taken", j["op"] + " " + k.split(",")[0]); c["DIFFER"] += 1; ex.setdefault(key, (j, w, g))
print(f"seed {SEED}: {len(jobs)} cases, {len(got)} answers; validate: {dict(c)}; the strict decoder alone: {dict(strict)}")
CUT = int(os.environ.get("CUT", 900))
for k, (j, w, g) in list(ex.items())[:int(os.environ.get("SHOW", 8))]: print("--", k, j["name"], j["text"][:CUT]); print("  want", json.dumps(w, ensure_ascii=False)[:CUT]); print("  got ", g[:CUT])
sys.exit(bool(c["DIFFER"] or strict["WRONG"] or len(got) != len(jobs)))
