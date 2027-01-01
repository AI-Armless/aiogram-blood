"""Differential test of aiogram.testing: the same random inputs go through Python aiogram and the port.

usage: diff_world.py PART [CASES] [SEED]     PART: markup | commands | ...
The port's side is the workspace member `diff_world` (blood build diff_world.main -o target/diff_world).
"""
import json, os, random, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__))
PART = sys.argv[1]; N = int(sys.argv[2]) if len(sys.argv) > 2 else 2000; SEED = int(sys.argv[3]) if len(sys.argv) > 3 else 1
R = random.Random(f"{PART}{SEED}")

from aiogram.types import User
from aiogram.test.errors import ApiRejection
from aiogram.test import markup as MK

def num(v):
    if isinstance(v, dict): return {k: num(x) for k, x in v.items()}
    if isinstance(v, list): return [num(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2**53 else v

PIECES = ["a", "b c", " ", "\n", "\r", "\t", "\0", "\v", "\f", "ё", "привет", "😀", "👨‍👩‍👧", "İ", "ΑΣ", "Σ", "ß", "\u00a0", "\u2028", "1", "42", "-", "+", "=", "|", "||", "{", "}", ".", "!", "(", ")", "[", "]", "#", ">", "<", "&", ";", "`", "```", "*", "_", "__", "~", "\\", "'", '"', "/", ":", "@", "?"]
HTML = ["<b>", "</b>", "<strong>", "</strong>", "<i>", "</i>", "<em>", "</em>", "<u>", "</u>", "<ins>", "</ins>", "<s>", "</s>", "<strike>", "</strike>", "<del>", "</del>", "<code>", "</code>", "<pre>", "</pre>", "<blockquote>", "</blockquote>", "<blockquote expandable>", "<tg-spoiler>", "</tg-spoiler>", '<span class="tg-spoiler">', "</span>", "<span>", '<code class="language-py">', "<code class=language-C.x>", "<br>", "<B>", "</B>", "</>", "<b >", "</b >", "< b>", "<a>", "</a>", '<a href="', "<a href='", "<a href=", "<a title=x href=\"", '">', "'>", "&lt;", "&gt", "&amp;", "&quot;", "&nbsp;", "&#65;", "&#x1F600;", "&#xD800;", "&#0;", "&#1114110;", "&#1114111;", "&#00000065;", "&#x", "&#", "</tg-emoji>", '<tg-emoji emoji-id="5368324170671202286">', '<tg-emoji emoji-id="', "<tg-time unix=1647531900>", "<tg-time unix='1' format='", '<tg-time unix="1647531900" format="wDT">', "</tg-time>", "<tg-time>", "<a =x>", "<b =", "<", ">", "</", "/>"]
URLS = ["https://t.me/x", "HTTP://Example.COM", "t.me", "tg://user?id=1", "tg://user?id=2&x=3", "tg:user/?x=1&id=3#f", "tg://user?id=9", "tg://user?id=--5", "tg://user?id=05", "tg://user?id=9223372036854775807", "tg://user?id=9223372036854775808", "tg://resolve?domain=x", "tg://Resolve/?domain=x", "TG://X", "tg:", "tg://", "ton://site", "ton://a.b", "ftp://x.y", "https://localhost", "https://u@x.org", "https://x.org:80", "https://x.org:8a/b", "https://x.org:", "https://ПРИВЕТ.рф/Ю?q#f", "https://ΟΔΟΣ.gr", "x.org?a=1", "x.org#a", "://x.org", "a b.org", "a\u00a0.org", "tg://emoji?id=5368324170671202286", "tg://emoji?id=0", "tg://emoji?id=-7", "tg://emoji/?x=1&id=8", "tg://emoji?x=1", "tg://emoji", "tg://emojis?id=1", "tg://emoji#id=1", "tg://time?unix=10&format=r", "tg://time?unix=1647531900", "tg://time?format=t", "tg://time?unix=1&unix=2&format=wd", "tg://time?unix=-1", "tg://time?unix=1&format=rr", "tg:time/?unix=3&format=wDT", "tg://times?unix=3", "https://x.org/a)b", "https://x.org/a\\)b", "https://x.org/١:٢", "https://x.org:٤٢/", "l", ""]
MD = ["*", "_", "__", "___", "~", "||", "`", "```", "```py\n", "```\n", "```\r\n", "```py", "[", "](", ")", "]", "![", "\\", "\\*", "\\.", "\\\\", "\\ё", ">", "\n>", "\n>x||\n", "**>", "\n", "||\n", "_\r__", "[](", "[a](https://t.me/x)", "[a](tg://user?id=1)", "![👍](tg://emoji?id=5368324170671202286)", "![t](tg://time?unix=10&format=r)", "*b*", "_i_", "__u__", "~s~", "||p||", "`c`", ">q\n"]
FORMATS = ["r", "w", "wD", "dt", "DT", "wdT", "x", "rr", "", "tw"]

def rand_html(depth=0):
    out = []
    for _ in range(R.randrange(0, 5)):
        k = R.random()
        if k < .35 or depth > 3: out.append(R.choice(PIECES[:25]))
        elif k < .75:
            t = R.choice(["b", "i", "u", "s", "code", "pre", "blockquote", "tg-spoiler", "strong", "em"])
            out.append(f"<{t}>{rand_html(depth + 1)}</{t}>")
        elif k < .85:
            q = R.choice(["'", '"'])
            out.append(f"<a href={q}{R.choice(URLS)}{q}>{rand_html(depth + 1)}</a>")
        elif k < .9: out.append(f'<tg-time unix="{R.choice(["0", "1", "1647531900", "-1", "x", "007"])}" format="{R.choice(FORMATS)}">{rand_html(depth + 1)}</tg-time>')
        elif k < .95: out.append(f'<tg-emoji emoji-id="{R.choice(["1", "0", "5368324170671202286", "99999999999999999999"])}">👍</tg-emoji>')
        else: out.append(f'<pre><code class="language-{R.choice(["py", "", "C++", "ё"])}">{R.choice(PIECES)}</code></pre>')
    return "".join(out)
def rand_md(v2, depth=0):
    out = []
    for _ in range(R.randrange(0, 5)):
        k = R.random()
        if k < .4 or depth > 3: out.append(R.choice(PIECES[:25]))
        elif k < .75:
            m = R.choice(["*", "_", "`", "```"] + (["__", "~", "||"] if v2 else []))
            out.append(m + (rand_md(v2, depth + 1) if v2 else R.choice(PIECES[:25])) + m)
        elif k < .9: out.append(f"{R.choice(['', '', '!']) if v2 else ''}[{rand_md(v2, depth + 1)}]{R.choice(['(' + R.choice(URLS) + ')'] * 9 + [''])}")
        elif v2: out.append("\n>" + rand_md(v2, depth + 1) + R.choice(["\n", "||\n", "||", ""]))
        else: out.append("```py\n" + R.choice(PIECES) + "```")
    return "".join(out)
def mutate(s):
    for _ in range(R.randrange(1, 4)):
        i = R.randrange(len(s) + 1); k = R.random()
        if k < .35: s = s[:i] + s[i + R.randrange(1, 4):]
        elif k < .8: s = s[:i] + R.choice(PIECES + HTML + MD) + s[i:]
        else: j = R.randrange(len(s) + 1); s = s[:i] + s[j:j + 5] + s[i:]
    return s
def soup(words): return "".join(R.choice(words) for _ in range(R.randrange(0, 12)))

def find_user(uid): return User(id=uid, is_bot=False, first_name=f"U{uid}") if 1 <= uid <= 3 else None
def ents(es): return [e.model_dump(mode="json", by_alias=True, exclude_none=True) for e in es]
def markup_cases():
    for _ in range(N):
        mode = R.choice(["HTML", "MarkdownV2", "Markdown"]); k = R.random()
        text = rand_html() if mode == "HTML" else rand_md(mode == "MarkdownV2")
        if k < .45: pass
        elif k < .8: text = mutate(text)
        else: text = soup((HTML if mode == "HTML" else MD) + PIECES + URLS)
        try:
            plain, es = MK.parse_entities(text, mode, find_user); want = {"text": plain, "entities": ents(es)}
        except ApiRejection as e: want = f"!{int(e.error_code)} {e.description}"
        yield {"op": "markup", "mode": mode, "text": text}, want
def command_cases():
    words = ["/start", "/", "@", "@bot", "@my_bot_1", "@ab", " ", "a", "é", "1", "_", "<", ">", "/a", "😀", "١", "\u0300", "ª", "Ⅷ", "²", "\n", ".", "-", "/" + "a" * 64, "/" + "a" * 65, "@" + "b" * 32, "@" + "b" * 33, chr(R.randrange(0x80, 0xd800))]
    for _ in range(N):
        text = "".join(R.choice(words) for _ in range(R.randrange(0, 9))) + (chr(R.choice([R.randrange(0x80, 0xd800), R.randrange(0x10000, 0x20000)])) + "/x" if R.random() < .3 else "")
        yield {"op": "commands", "text": text}, ents(MK.bot_command_entities(text))

# --- random Bot API objects ------------------------------------------------------------------------
D = json.load(open(os.path.join(H, "api.json"))); TY = {t["name"]: t for t in D["types"]}; UN = {u["name"]: u for u in D["unions"]}
import aiogram.types as T, aiogram.methods as M
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.test.defaults import resolve_defaults
WORDS = ["a", "привет", "😀 x", 'q"uo\\te', "line\nbreak", "<b>&amp;</b>", "0", "null", "x y"]
def has_file(t): return t["k"] == "inputfile" or ("of" in t and has_file(t["of"]))
def val(t, depth, p, name=""):
    k = t["k"]
    if "lit" in t: return t["lit"]
    if k == "bool": return R.random() < .5
    if k == "i64": return R.choice([0, 1, -1, 7, -1001234567890, 2**52, R.randrange(10**6)])
    if k == "f64": return R.choice([0.0, 1.5, -3.25, 55.751244, 100.0])
    if k == "str":
        if name.endswith("parse_mode"): return R.choice(["HTML", "MarkdownV2", "Markdown", "html", "none", "None", "", "BBCode"] if R.random() < .3 else ["HTML", "MarkdownV2"])
        if name in TEXTS: return R.choice([rand_html(2), rand_md(True, 2), rand_md(False, 2), "", " ", "<b> </b>", "**", "plain", "*x* y", "_😀_ `c`", "*a* [l](https://t.me/x)", "<b>x</b> y", "<i>😀</i>&lt;", "<u>a</u>"])
        return R.choice(WORDS)
    if k == "datetime": return R.choice([1, 1700000000, R.randrange(1, 2 * 10**9)])
    if k == "timedelta": return 60
    if k == "obj": return obj(TY[t["n"]], depth + 1, p)
    if k == "union":
        u = t["n"]
        if u == "ChatIdUnion": return R.choice([5, -100777, "@name"])
        if u == "DateTimeUnion": return 1700000123
        if u == "InputFileUnion": return R.choice(["file_id", "https://e.x/a.png"])
        ms = [m for m in UN[u]["members"] if not (m["k"] == "obj" and any(has_file(f["t"]) and f["d"] is None for f in TY[m["n"]]["fields"]))]
        if depth > 5: ms = [m for m in ms if m["k"] == "str"] or ms
        return val(R.choice(ms), depth + 1, p)
    if k == "list": return [val(t["of"], depth + 1, p) for _ in range(R.randrange(0, 3) if depth < 6 else 0)]
    if k in ("opt", "def"): return val(t["of"], depth, p, name)
    raise ValueError(t)
TEXTS = {"text", "message_text", "caption", "title", "quote", "question", "explanation", "description"}
def obj(m, depth, p):
    o = {}
    for f in m["fields"]:
        if has_file(f["t"]): continue
        if f["d"] is not None and "lit" not in f["t"] and R.random() > p / (1 + depth * .5): continue
        o[f["wire"]] = val(f["t"], depth, p, f["name"])
    return o
def enc(o):
    import datetime
    if isinstance(o, datetime.datetime): return round(o.timestamp())
    if isinstance(o, datetime.timedelta): return o.total_seconds()
    raise TypeError(type(o))
from aiogram.client.default import Default
def resolved(v):  # an unresolved bot default is no value
    if isinstance(v, dict): return {k: resolved(x) for k, x in v.items() if not isinstance(x, Default)}
    return [resolved(x) for x in v] if isinstance(v, list) else v
def dump(o): return json.loads(json.dumps(resolved(o.model_dump(by_alias=True, mode="python", warnings=False, exclude_none=True)), default=enc))

def mode_cases():
    bot = Bot("42:TEST", default=DefaultBotProperties()); n = 0
    ms = [m for m in D["methods"] if "parse_mode" in json.dumps(reach(m))]
    while n < N:
        m = R.choice(ms)
        try: method = resolve_defaults(getattr(M, m["name"]).model_validate(obj(m, 0, R.choice([.4, .7, 1]))), bot)
        except ValueError: continue
        before = dump(method)
        try: want = dump(MK.apply_parse_modes(method, find_user))
        except ApiRejection as e: want = f"!{int(e.error_code)} {e.description}"
        n += 1
        yield {"op": "modes", "mode": m["api"], "text": json.dumps(before, ensure_ascii=False)}, want
def reach(m, seen=None):
    """Field names of everything a method or type can carry."""
    seen = {} if seen is None else seen
    if m["name"] in seen: return seen
    seen[m["name"]] = [f["name"] for f in m["fields"]]
    def go(t):
        if "of" in t: go(t["of"])
        elif t["k"] == "obj": reach(TY[t["n"]], seen)
        elif t["k"] == "union" and t["n"] not in seen:
            seen[t["n"]] = []
            for x in UN.get(t["n"], {"members": []})["members"]: go(x)
    for f in m["fields"]: go(f["t"])
    return seen

# --- synthesis -----------------------------------------------------------------------------------------
import datetime, pydantic
from aiogram.test import synthesis as SY
from aiogram.types.input_file import BufferedInputFile, URLInputFile
PRIM = {"bool": "b", "i64": "i", "f64": "f", "str": "s", "datetime": "d", "timedelta": "t", "inputfile": "F"}
def spell(t):
    k = t["k"]
    if "lit" in t: return "=" + PRIM[k]
    if k in PRIM: return PRIM[k]
    if k == "obj": return t["n"]
    if k == "union": return "@" + ("MessageOrBoolUnion" if t["n"].startswith("?") else t["n"])
    return {"list": "[", "opt": "?", "def": "!"}[k] + spell(t["of"])
def plain(v):
    if isinstance(v, pydantic.BaseModel): return dump(v)
    if isinstance(v, list): return [plain(x) for x in v]
    if isinstance(v, (datetime.datetime, datetime.timedelta)): return int(enc(v))
    return v
class Files:
    """What a world gives the synthesizer: a number per file and the contents."""
    def __init__(self, last, held): self.last = last; self.held = {k: b"" for k in held}
    def next(self): self.last += 1; return self.last
def context():
    files = Files(R.randrange(0, 4), R.sample(["file-1", "file-2", "file-3", "file-5", "x"], R.randrange(0, 5))) if R.random() < .6 else None
    chat = {"id": R.choice([-5, 7]), "type": R.choice(["group", "private"]), **({"title": "Team ё"} if R.random() < .5 else {})} if R.random() < .6 else None
    user = {"id": 7, "is_bot": False, "first_name": "Alice 😀"} if R.random() < .6 else None
    unix = R.choice([0, 1767268800, 1900000000]); counter = R.randrange(0, 5)
    spec = {"chat": chat, "user": user, "date": unix, "counter": counter, "files": None if files is None else list(files.held), "last_number": files.last if files else 0}
    ctx = SY.SynthesisContext(chat=chat and T.Chat(**chat), user=user and T.User(**user), date=datetime.datetime.fromtimestamp(unix, datetime.timezone.utc), counter=counter,
                              file_numbers=files and files.next, files=files and files.held)
    return spec, ctx, files
def after(value, ctx, files): return {"value": plain(value), "counter": ctx.counter, "last_number": files.last if files else 0, "files": {k: v.decode() for k, v in files.held.items()} if files else {}}
SKIPPED = []
def synth_cases():
    """Every method's result, every type, and every field as nonempty(), each in N contexts."""
    for _ in range(N):
        for m in D["methods"]:
            spec, ctx, files = context()
            yield {"op": "synth", "mode": "result", "text": json.dumps({"ty": m["name"], "name": "", "context": spec})}, after(SY.synthesize_result(getattr(M, m["name"]).__returning__, ctx), ctx, files)
        for m in D["types"]:
            cls = getattr(T, m["name"]); spec, ctx, files = context(); name = R.choice(["result", "chat", "file"])
            yield synth_case("synthesize", m["name"], name, spec, files, ctx, lambda: SY.synthesize(cls, ctx, name=name))
            f = R.choice(m["fields"] or [None])
            if f is None: continue
            info = cls.model_fields[f["name"]]; spec, ctx, files = context()
            case = synth_case("field", m["name"], f["name"], spec, files, ctx, lambda: SY.nonempty(info.annotation, ctx, name=f["name"]))
            # Python gives up on an annotated union or date inside an Optional or a list; the port doesn't (see PARITY.md).
            if isinstance(case[1], str) and ("typing.Annotated" in case[1] or "MaybeInaccessibleMessageUnion" in case[1]): SKIPPED.append(m["name"] + "." + f["name"]); continue
            yield case
def synth_case(mode, ty, name, spec, files, ctx, run):
    try: want = after(run(), ctx, files)
    except SY.SynthesisError as e: want = "!" + str(e)
    except pydantic.ValidationError: want = "!invalid"
    return {"op": "synth", "mode": mode, "text": json.dumps({"ty": ty, "name": name, "context": spec})}, want
def passed_cases():
    for _ in range(N):
        spec, ctx, files = context()
        item = {"file_id": R.choice(["file-7", "a"]), "file_unique_id": "u", "file_size": 3}
        payload = R.choice([item, [item, {**item, "file_id": "file-8"}], {"emoji": "x"}] if R.random() < .9 else [[]])
        kind = R.choice(["id", "id", "url", "bytes", "remote"])
        media = {"id": R.choice(["abc", "file-3", "", "ё"]), "url": R.choice(["http://x.y/z", "https://x.y/z"]), "bytes": "attach://file0", "remote": "attach://file1"}[kind]
        if kind == "id" and payload in ({"emoji": "x"},): continue
        obj_ = lambda p: T.Document(**p) if "file_id" in p else T.Dice(emoji="x", value=1)
        up = {"bytes": BufferedInputFile(b"data", "n"), "remote": URLInputFile("https://x.y")}.get(kind, media)
        py = [obj_(p) for p in payload] if isinstance(payload, list) else obj_(payload)
        out = after(SY.with_passed_file(py, up, ctx), ctx, files); out["value"] = [x if "file_id" in x else {"emoji": "x"} for x in out["value"]] if isinstance(payload, list) else out["value"] if "file_id" in out["value"] else {"emoji": "x"}
        yield {"op": "synth", "mode": "passed", "text": json.dumps({"ty": json.dumps(payload), "name": media, "context": spec})}, out

# --- rich messages -----------------------------------------------------------------------------------------
from aiogram.test import rich as RI
def upload(node):
    """Puts real files where the JSON has `attach://`."""
    if isinstance(node, list): [upload(x) for x in node]
    elif isinstance(node, pydantic.BaseModel):
        for k, v in list(node.__dict__.items()):
            if k == "media" and isinstance(v, str) and v.startswith("attach://"):
                node.__dict__[k] = BufferedInputFile(b"data", "n") if v.endswith("0") else URLInputFile("https://x.y")
            else: upload(v)
RICH = ["InputRichMessage"]
def rich_cases():
    n = 0; bot = Bot("42:TEST", default=DefaultBotProperties())
    while n < N:
        o = obj(TY["InputRichMessage"], 0, R.choice([.6, 1, 1.6]))
        if R.random() < .6: o = json.loads(json.dumps(o).replace('"media": "file_id"', f'"media": "attach://file{R.randrange(2)}"'))
        try: message = resolve_defaults(T.InputRichMessage.model_validate(o), bot)
        except ValueError: continue
        n += 1; before = dump(message); upload(message); spec, ctx, files = context()
        try: want = after(RI.materialize_rich_message(message, ctx), ctx, files)
        except SY.SynthesisError as e: want = "!" + str(e)
        yield {"op": "synth", "mode": "rich", "text": json.dumps({"ty": json.dumps(before), "name": "", "context": spec})}, want

PARTS = {"rich": rich_cases, "synth": synth_cases, "passed": passed_cases, "modes": mode_cases, "markup": markup_cases, "commands": command_cases}
def main():
    jobs, want = zip(*PARTS[PART]())
    want = list(want)
    if os.environ.get("INJECT"): want[len(want) // 2] = {"injected": "wrong answer"}
    exe = os.environ.get("DIFF_WORLD", os.path.join(H, "..", "target", "diff_world"))
    got = subprocess.run([exe], input=("\n".join(json.dumps(j) for j in jobs) + "\n").encode(), capture_output=True)
    if got.returncode: print("exit", got.returncode, got.stderr.decode()[-2000:])
    lines = got.stdout.decode().split("\n")[:-1]
    bad, refused = [], 0
    for j, w, g in zip(jobs, want, lines):
        try: g = json.loads(g)
        except ValueError: pass
        if num(g) != num(w): bad.append((j, w, g))
        elif isinstance(w, str) and w.startswith("!"): refused += 1
    print(f"{PART}: {len(jobs)} cases, {len(lines)} answered, {len(lines) - len(bad)} equal ({refused} refused by both), {len(bad)} differ")
    if SKIPPED: print(f"  {len(SKIPPED)} more that only Python refuses, in {len(set(SKIPPED))} fields")
    bad.sort(key=lambda b: len(json.dumps(b[0])))
    for j, w, g in bad[:int(os.environ.get("SHOW", 5))]:
        print("-- in  ", json.dumps(j, ensure_ascii=False)[:1500]); print("   want", json.dumps(w, ensure_ascii=False)[:1500]); print("   got ", json.dumps(g, ensure_ascii=False)[:1500])
    sys.exit(1 if bad or len(lines) != len(jobs) else 0)
main()
