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

# --- random lives of a world --------------------------------------------------------------------------------
import dataclasses, types as pytypes
from aiogram.test import world as W, blueprint as BP
from aiogram.test.environment import BotTestEnvironment
UTC = datetime.timezone.utc
STATUSES = ["creator", "administrator", "member", "restricted", "left", "kicked"]
NAMES = ["Alice", "Боб", "it's", 'q"x', "😀", "x"]
KINDS = {k.value: k for k in W.QueryKind}
def flags(model, p=.5): return {n: R.random() < .5 for n, f in model.model_fields.items() if f.is_required() or R.random() < p}
def scopes():
    return R.choice([None, {"type": "default"}, {"type": "all_private_chats"}, {"type": "chat", "chat_id": R.choice([5, "@x"])}, {"type": "chat_member", "chat_id": 5, "user_id": 7}, {"type": "chat_administrators", "chat_id": -7}])
SCOPE = {"default": T.BotCommandScopeDefault, "all_private_chats": T.BotCommandScopeAllPrivateChats, "chat": T.BotCommandScopeChat, "chat_member": T.BotCommandScopeChatMember, "chat_administrators": T.BotCommandScopeChatAdministrators}
def scope_of(v): return v and SCOPE[v["type"]](**v)
def key_text(key): return json.dumps({k: v for k, v in key[:-1]}, separators=(",", ":"), ensure_ascii=False) + (key[-1] or "")
def js(v):
    """Any value of the world as JSON without its Nones."""
    if isinstance(v, pydantic.BaseModel): return dump(v)
    if dataclasses.is_dataclass(v): return {f.name: js(getattr(v, f.name)) for f in dataclasses.fields(v) if f.name not in ("chat", "world", "is_general") and getattr(v, f.name) is not None}
    if isinstance(v, dict): return [[js(k), js(x)] for k, x in v.items()]
    if isinstance(v, (list, tuple)): return [js(x) for x in v]
    if isinstance(v, set): return sorted(v)
    if isinstance(v, datetime.datetime): return round(v.timestamp())
    return v
def ns(t): return (t - datetime.datetime(1970, 1, 1, tzinfo=UTC)) // datetime.timedelta(microseconds=1) * 1000
def dump_world(w):
    chats = [drop({"chat": js(c.as_chat()), "members": js(list(c.members.values())), "messages": js(c.messages), "deleted": js(c.deleted_message_ids), "pinned": c.pinned_message_ids,
        "joins": js(c.join_requests), "reactions": js(c.reactions), "last": c.last_message_id, "sent": js(c.sent_ephemeral), "received": js(c.received_ephemeral), "last_ephemeral": c.last_ephemeral_message_id,
        "permissions": js(c.permissions), "links": js(c.invite_links), "is_forum": c.is_forum, "topics": [js(c.general_topic), *js(list(c.topics.values()))], "deleted_topics": js(c.deleted_topic_ids), "community": c.community_id}) for c in w.chats.values()]
    return {"now": ns(w.now), "bot": js(w.bot_user), "users": js(list(w.users.values())), "chats": chats, "connections": js(list(w.business_connections.values())), "communities": js(list(w.communities.values())),
        "commands": [[key_text(k), js(v)] for k, v in w.profile.commands.items()], "names": [[k or "", v] for k, v in w.profile.name.items()], "descriptions": [[k or "", v] for k, v in w.profile.description.items()],
        "pending": [[k, str(v)] for k, v in w.pending_queries.items()], "issued": [[k, ns(v)] for k, v in w.query_issued.items()], "polls": [js(p.as_poll()) for p in w.polls.values()], "votes": [js(p.votes) for p in w.polls.values()],
        "opening": w.stars.opening_balance, "transactions": js(w.stars.transactions), "charges": js(list(w.stars.charges.values())), "gifts": js(list(w.owned_gifts.values())), "sets": js(list(w.sticker_sets.values())),
        "last_update": w.last_update_id, "last_query": w.last_query_id, "last_file": w.last_file_number}
def drop(d): return {k: v for k, v in d.items() if v is not None}

class Spec:
    """What the Python blueprint hands back, by the ids the port works with."""
    def __init__(self): self.b = BP.Blueprint(); self.users = [42]; self.chats = []
    def user(self, i): return self.b.bot if i == 42 else next(u for u in self.b.users if u.id == i)
    def chat(self, i): return next(c for c in self.b.chats if c.id == i)
def declare_op(s):
    b = s.b; k = R.choice(["user"] * 3 + ["private", "group", "supergroup", "supergroup", "channel", "member", "member", "topic", "topic", "poll", "poll", "business", "community", "link", "stickers", "stars", "gift", "commands", "profile"])
    if k in ("private", "member", "business", "gift") and len(s.users) < 2 or k in ("member", "topic", "poll", "community", "link") and not s.chats: k = "user"
    user = R.choice(s.users[1:] or [42]); chat = R.choice(s.chats or [0]); name = R.choice(NAMES); word = R.choice([None, "x", "ж"])
    op = {"op": k, "name": name}
    if k == "user":
        op.update(word=word, text=R.choice(["", "alice", "bob"]), some=R.choice([None] * 5 + [7, 42, 1001]), flag=R.random() < .2, n=R.choice([0, 0, 0, 1]))
        def run(): u = b.add_user(name, last_name=word, username=op["text"] or None, id=op["some"], is_bot=op["flag"], bot_to_bot_mode=op["n"] == 1); s.users.append(u.id); return u.id
    elif k == "private":
        op.update(user=user)
        if user in s.chats: return None
        def run(): c = b.add_private_chat(s.user(user)); s.chats.append(c.id); return c.id
    elif k in ("group", "supergroup", "channel"):
        pairs = [[R.choice(s.users), R.choice(STATUSES)] for _ in range(R.randrange(4))]
        op.update(pairs=pairs, some=R.choice([None] * 5 + [-5, -1000, -1001000000000]), word=R.choice([None, None, "administrator", "member", "kicked"]), flag=R.random() < .3)
        perms = flags(T.ChatPermissions) if R.random() < .4 and k != "channel" else None; op["value"] = perms
        kw = {} if k == "channel" else {"permissions": None if perms is None else T.ChatPermissions(**perms)}
        if k == "supergroup": kw["is_forum"] = op["flag"]
        def run(): c = getattr(b, "add_" + k)(name, members=dict(map(tuple, pairs)), id=op["some"], bot_status=op["word"], **kw); s.chats.append(c.id); return c.id
    elif k == "member":
        n = R.randrange(3); value = flags(T.ChatAdministratorRights) if n == 1 else flags(T.ChatPermissions) if n == 2 else None
        op.update(chat=chat, user=user, n=n, value=value, word=R.choice([None, None, *STATUSES]), text=R.choice(["", "tag"]), name=R.choice(["", "Boss"]))
        def run(): b.set_member(s.chat(chat), s.user(user), status=op["word"], tag=op["text"] or None, custom_title=op["name"] or None, rights=T.ChatAdministratorRights(**value) if n == 1 else None, permissions=T.ChatPermissions(**value) if n == 2 else None); return True
    elif k == "topic":
        op.update(chat=chat, n=R.choice([5, 7322096]), word=word, some=R.choice([None, *s.users]))
        def run(): b.add_topic(s.chat(chat), name, icon_color=op["n"], icon_custom_emoji_id=word, creator=op["some"]); return len(b.topics) - 1
    elif k == "poll": op.update(poll_op(chat)); run = lambda: (b.add_poll(s.chat(chat), op["text"], op["words"], **poll_kw(op, 3)), len(b.polls) - 1)[1]
    elif k == "business":
        op.update(user=user, word=R.choice([None, None, "bc-1", "x"]), flag=R.random() < .7, n=R.randrange(2)); run = lambda: b.add_business_connection(s.user(user), id=op["word"], is_enabled=op["flag"], can_reply=op["n"] == 1).id
    elif k == "community":
        ids = R.sample(s.chats, R.randrange(len(s.chats) + 1)); op.update(ids=ids, some=R.choice([None, None, 5000, 9])); run = lambda: b.add_community(name, chats=[s.chat(i) for i in ids], id=op["some"]).id
    elif k == "link": op.update(chat=chat, word=word, some=R.choice([None, 3]), flag=R.random() < .5); run = lambda: b.add_invite_link(s.chat(chat), url=word, name=name, member_limit=op["some"], is_primary=op["flag"]).invite_link
    elif k == "stickers": op.update(name=R.choice(["p", "q"]), text="T", n=R.randrange(4)); run = lambda: bool(b.add_sticker_set(op["name"], "T", stickers=op["n"]))
    elif k == "stars": op.update(n=R.randrange(-5, 100)); run = lambda: bool(b.set_star_balance(op["n"]))
    elif k == "gift": op.update(user=user, n=R.randrange(50), flag=R.random() < .5); run = lambda: b.add_owned_gift(s.user(user), name, star_count=op["n"], is_unique=op["flag"]).owned_gift_id
    elif k == "commands":
        v = scopes(); op.update(value=v, word=R.choice([None, "", "ru"]), text="d"); run = lambda: bool(b.set_bot_commands([T.BotCommand(command=name, description="d")], scope=scope_of(v), language_code=op["word"]))
    else: op.update(word=R.choice([None, "", "ru"]), text=R.choice(["", "about"]), name=R.choice(["", "Bot"])); run = lambda: bool(b.set_bot_profile(name=op["name"], description=op["text"], language_code=op["word"]))
    return op, run
def poll_op(chat=0): return {"chat": chat, "text": R.choice(["Q?", "😀"]), "words": R.sample(["a", "b", "c", "d"], R.randrange(1, 4)), "word": R.choice([None, None, "regular", "quiz", "quiz"]), "n": R.randrange(4), "flag": R.random() < .5, "ids": R.choice([None, None, [0], [1], [0, 1], [5, -1], []])}
def poll_kw(op, most):
    kw = {"type" if most == 3 else "poll_type": op["word"], "correct_option_ids": op["ids"]}
    for i, n in enumerate(["is_anonymous", "allows_revoting", "allows_multiple_answers"][:most], 1):
        if op["n"] == i: kw[n] = op["flag"]
    return kw

def message_of(w, chat, mid, op):
    return dict(message_id=mid, date=w.next_date(), chat=chat.as_chat(), message_thread_id=op.get("some"), text=op.get("text") or None, caption=op.get("name") or None, reply_markup=T.InlineKeyboardMarkup(inline_keyboard=[]) if op.get("flag") else None)
def pick_id(c): return R.choice([m.message_id for m in c.messages[-6:]] or [1]) if R.random() < .85 else R.randrange(12)
STEPS = ["message"] * 6 + ["update", "update", "replace", "copy", "delete", "pin", "find", "react", "react", "react", "ephemeral", "ephemeral", "ephemeral_command", "ephemeral_edit", "ephemeral_delete", "ephemeral_find", "stored", "create_topic", "create_topic", "drop_topic", "topic", "topic",
    "describe", "link", "primary", "join", "member", "present", "status", "status", "status", "join_or_leave", "join_or_leave", "allow", "allow", "chat_member", "chat_member", "lift", "business_message", "chat"] + \
    ["user", "advance", "advance", "advance", "update_id", "file_number", "query", "query", "answer", "answer", "open", "me", "address", "connection", "community", "sticker_set", "sticker_index", "sticker_drop", "gifts", "gift", "star", "star", "star_list", "charge", "poll", "vote", "vote", "localized", "scope", "granted", "scoped", "mask"]
def step_op(w):
    k = R.choice(STEPS); users = [42, *w.users]; user = R.choice(users) if R.random() < .95 else 31337
    chats = list(w.chats); chat = R.choice(chats) if chats and R.random() < .97 else 404
    c = w.chats.get(chat) or W.ChatState(id=chat); threads = [None, *c.topics, *c.deleted_topic_ids, 1, 77]
    op = {"op": k, "chat": chat, "user": user}; text = R.choice(["hi", "", "it's", "я" * 61, "a\nb"]); word = R.choice([None, "x", "ru"])
    get = lambda: w.chat(chat)
    if k == "message":
        op.update(text=text, name=R.choice(["", "", "cap"]), flag=R.random() < .2, some=R.choice(threads), id=R.choice([0] * 6 + [R.randrange(1, 30)]), user=R.choice([0, user]))
        def run():
            chat_ = get(); mid = op["id"] or chat_.allocate_message_id(); values = message_of(w, chat_, mid, op)
            m = T.Message(**values, **W.posted_by(chat_, W.group_anonymous_bot() if op["user"] == 0 else w.user(op["user"]).as_user())); chat_.add_message(m); return next(i for i, x in enumerate(chat_.messages) if x is m)
    elif k == "update": op.update(id=pick_id(c), text=text, n=R.randrange(100)); run = lambda: get().update_message(op["id"], text=text, edit_date=op["n"])
    elif k == "replace":
        op.update(id=pick_id(c), text=text)
        def run(): chat_ = get(); m = T.Message(**message_of(w, chat_, op["id"], op)); chat_.replace_message(m); return next(i for i, x in enumerate(chat_.messages) if x is m)
    elif k == "copy":
        target = R.choice(chats or [404]); op.update(id=pick_id(c), n=target)
        def run():
            source = get(); to = w.chat(target); original = source.require_message(op["id"]); m = to.add_derived(original, message_id=to.allocate_message_id(), chat=to.as_chat()); return next(i for i, x in enumerate(to.messages) if x is m)
    elif k == "delete": op.update(id=pick_id(c)); run = lambda: get().delete_message(op["id"]) or True
    elif k == "pin": op.update(id=pick_id(c)); run = lambda: get().pinned_message_ids.append(op["id"]) or True
    elif k == "find": op.update(id=pick_id(c)); run = lambda: get().find_message(op["id"])
    elif k == "react":
        rs = R.sample([{"type": "emoji", "emoji": "👍"}, {"type": "emoji", "emoji": "🔥"}, {"type": "paid"}, {"type": "custom_emoji", "custom_emoji_id": "5"}], R.randrange(3)); op.update(id=pick_id(c), value=rs)
        ty_ = {"emoji": T.ReactionTypeEmoji, "paid": T.ReactionTypePaid, "custom_emoji": T.ReactionTypeCustomEmoji}
        def run(): chat_ = get(); chat_.set_reaction(op["id"], user, [ty_[r["type"]](**r) for r in rs]); return chat_.reaction_counts(op["id"])
    elif k in ("ephemeral", "ephemeral_command"):
        op.update(text=text, user=R.choice([0, user, user, user]), id=R.choice([0, R.randrange(1, 9)]))
        def run():
            chat_ = get(); who = op["user"]; values = message_of(w, chat_, 0, op)
            if k == "ephemeral":
                values["ephemeral_message_id"] = chat_.allocate_ephemeral_message_id(); values["receiver_user"] = w.user(who).as_user() if who else None; chat_.add_ephemeral_message(T.Message(**values))
            else: values["ephemeral_message_id"] = op["id"] or None; values["from_user"] = w.user(who).as_user() if who else None; chat_.add_ephemeral_command(T.Message(**values))
            return chat_.last_ephemeral_message_id
    elif k.startswith("ephemeral_"):
        held = [(u, m.ephemeral_message_id) for s_ in (c.sent_ephemeral, c.received_ephemeral) for u, ms in s_.items() for m in ms]
        if held and R.random() < .8: op["user"], op["id"] = R.choice(held)
        else: op["id"] = R.randrange(1, 9)
        op["text"] = text
        if k == "ephemeral_edit": run = lambda: get().update_ephemeral_message(op["user"], op["id"], text=text)
        elif k == "ephemeral_delete": run = lambda: get().delete_ephemeral_message(op["user"], op["id"]) or True
        else: run = lambda: [f(*a) for f, a in ((get().find_ephemeral_message, (op["user"], op["id"])), (get().find_any_ephemeral, (op["id"],)), (get().find_ephemeral_command, (op["id"],)))]
    elif k == "stored": run = lambda: get().stored_messages()
    elif k == "create_topic":
        op.update(name=R.choice(NAMES), n=5, word=word, some=R.choice([None, user]), user=R.choice([0, user]))
        run = lambda: (lambda chat_, who: W.create_topic(chat_, name=op["name"], date=w.next_date(), icon_color=5, icon_custom_emoji_id=word, from_user=who, creator_id=op["some"]).as_forum_topic())(get(), w.user(op["user"]).as_user() if op["user"] else None)
    elif k == "drop_topic":
        op.update(some=R.choice(threads), flag=R.random() < .5)
        def run():
            chat_ = get(); t = chat_.topic_for_call(op["some"], sending=op["flag"])
            if not t.is_general: del chat_.topics[op["some"]]; chat_.deleted_topic_ids.add(op["some"])
            return True
    elif k == "topic":
        op.update(some=R.choice(threads), flag=R.random() < .3)
        def run(): t = get().topic(op["some"]); root = t.root_reply({"reply_to_message": 1 if op["flag"] else None}); return [t.label, t.describe_messages(), str(root["reply_to_message"].message_id) if root else "none"]
    elif k == "describe":
        def run():
            chat_ = get(); newest = W.newest_match(chat_.messages, lambda m: m.text is not None)
            return [chat_.describe_messages(), W._describe_messages(chat_.ephemeral_messages(user), "ephemeral view"), str(newest.message_id if newest else 0),
                    f"Timed out after 1.5s waiting for x in {chat_.label}. {W._describe_messages(chat_.messages, 'chat')}{chat_._ephemeral_hint()}"]
    elif k == "link": op["text"] = R.choice([x.invite_link for x in c.invite_links] or ["?"]) if R.random() < .8 else "nope"; run = lambda: (lambda x: x.as_chat_invite_link(w.user(x.creator_id).as_user()))(get().invite_link(op["text"]))
    elif k == "primary": op["text"] = f"l{R.randrange(99)}"; run = lambda: (get().replace_primary_invite_link(op["text"], user), len(get().invite_links) - 1)[1]
    elif k == "join": run = lambda: get().join_requests.add(user) or True
    elif k == "member": run = lambda: get().member(user)
    elif k == "present": run = lambda: [m.user_id for m in get().present_members()]
    elif k in ("status", "join_or_leave"):
        op.update(name=R.choice(STATUSES), some=R.choice([None, round(w.now.timestamp()) + R.randrange(-3, 9)]))
        def run():
            m = get().member(user); (m.set_status if k == "status" else m.join_or_leave)(op["name"])
            if op["some"] is not None: m.until_date = datetime.datetime.fromtimestamp(op["some"], UTC)
            return m
    elif k == "allow":
        n = R.choice([1, 2]); value = R.choice([None, flags(T.ChatAdministratorRights if n == 1 else T.ChatPermissions)]); op.update(n=n, value=value, some=R.choice([None, 42]), word=word)
        def run():
            m = get().member(user)
            if n == 1: m.rights = value and T.ChatAdministratorRights(**value); m.promoted_by = op["some"]; m.custom_title = word
            else: m.permissions = None if value is None else T.ChatPermissions(**value); m.tag = word
            return True
    elif k == "chat_member": op["some"] = R.choice([None, 42]); run = lambda: (lambda chat_: chat_.member(user).as_chat_member(w.user(user).as_user(), chat_.type, op["some"]))(get())
    elif k == "lift": run = lambda: (lambda m: (m.lift_restriction(), m.is_present)[1])(get().member(user))
    elif k == "business_message": op["name"] = R.choice([*w.business_connections, "none"]); run = lambda: (lambda chat_: chat_.allocate_message_id(w.business_connection(op["name"])))(get())
    elif k == "chat": run = lambda: get().as_chat()
    elif k == "user": run = lambda: w.user(user).as_user()
    elif k == "advance": step = R.choice([0, 1, 500_000, 1_500_000, 2_000_000, 10_000_000, 60_000_000, R.randrange(10**7)]); op["n"] = step * 1000; run = lambda: (w.move_clock(w.now + datetime.timedelta(microseconds=step)), w.next_date())[1]
    elif k == "update_id": run = w.next_update_id
    elif k == "file_number": run = w.next_file_number
    elif k == "query": op["name"] = R.choice([*KINDS, ""]); run = lambda: w.next_query_id(KINDS.get(op["name"]))
    elif k == "answer":
        pend = list(w.pending_queries.items()); qid, kind = R.choice(pend) if pend and R.random() < .8 else (str(R.randrange(9)), R.choice(list(KINDS)))
        if R.random() < .1: kind = R.choice(list(KINDS))
        op.update(text=qid, name=str(kind)); run = lambda: w.answer_query(KINDS[str(kind)], qid) or True
    elif k == "open": run = lambda: w.ensure_private_chat(user).as_chat()
    elif k == "me": op["flag"] = R.random() < .5; run = lambda: (setattr(w, "bot_group_privacy", op["flag"]), w.bot_me())[1]
    elif k == "address": op["value"] = R.choice([user, "alice", "@alice", "@bob", "@nobody", ""]); run = lambda: BotTestEnvironment.resolve_addressing(pytypes.SimpleNamespace(world=w), op["value"])
    elif k == "connection": op["text"] = R.choice([*w.business_connections, "none"]); run = lambda: (lambda x: x.as_business_connection(w.user(x.user_id).as_user()))(w.business_connection(op["text"]))
    elif k == "community": op["id"] = R.choice([*w.communities, 1]); run = lambda: w.community(op["id"]).as_community()
    elif k.startswith("sticker_"):
        op.update(text=R.choice([*w.sticker_sets, "none"]), name=R.choice(["p-1", "p-2", "q-1", "q-3"]))
        if k == "sticker_set": run = lambda: w.sticker_set(op["text"]).as_sticker_set()
        elif k == "sticker_index": run = lambda: w.sticker_set(op["text"]).index_of(op["name"])
        else: run = lambda: (lambda x: (x.stickers.pop(x.index_of(op["name"])), x.name)[1])(w.sticker_set_containing(op["name"]))
    elif k == "gifts": run = lambda: [g.owned_gift_id for g in w.gifts_of(user)]
    elif k == "gift":
        op["text"] = R.choice([*w.owned_gifts, "none"])
        def run(): g = w.owned_gift(op["text"]); g.owner_id = user; return g.star_count
    elif k == "star":
        op.update(text=f"s{R.randrange(40)}", n=R.randrange(-20, 50), word=word, some=R.choice([None, user]), flag=R.random() < .5)
        if op["text"] in w.stars.charges: op["flag"] = False
        def run():
            w.stars.record(op["text"], op["n"], w.next_date(), word, op["some"])
            if op["flag"]: w.stars.charges[op["text"]] = W.ChargeState(id=op["text"], user_id=user, amount=op["n"])
            return w.stars.balance
    elif k == "star_list":
        who = lambda i: None if i is None else w.bot_user.as_user() if i == 42 else w.users[i].as_user() if i in w.users else None
        run = lambda: [t.as_star_transaction(who(t.partner_id)) for t in w.stars.transactions]
    elif k == "charge":
        op["text"] = R.choice([*w.stars.charges, "none"])
        def run(): x = w.stars.charge(op["text"]); x.is_refunded = True; return x.amount
    elif k == "poll":
        op.update(poll_op(chat)); op["some"] = R.choice([None, 30])
        def run(): p = W.new_poll(w.next_query_id(), op["text"], op["words"], members_only=op["flag"], open_period=op["some"], **poll_kw(op, 2)); w.polls[p.id] = p; return p.as_poll()
    elif k == "vote":
        op.update(text=R.choice([*w.polls, "0"]), ids=R.choice([[], [0], [1], [0, 1]]), flag=R.random() < .3)
        def run():
            p = w.poll(op["text"]); p.is_closed = op["flag"]
            if op["ids"]: p.votes[user] = op["ids"]
            else: p.votes.pop(user, None)
            return p.as_poll()
    elif k == "localized":
        op.update(word=R.choice([None, "", "ru"]), text=text, flag=R.random() < .7)
        def run(): f = w.profile; f.set_localized(f.name, op["word"], text if op["flag"] else None); return [f.localized(f.name, "ru"), f.localized(f.name, op["word"]), f.localized(f.name, None)]
    elif k == "scope": v = scopes(); op.update(value=v, word=word); run = lambda: key_text(W.scope_key(scope_of(v), word))
    elif k == "granted": v = flags(T.ChatPermissions, .3); op.update(value=v, flag=R.random() < .5); run = lambda: W.granted_permissions(T.ChatPermissions(**v), op["flag"] or None)
    elif k == "scoped": v = flags(T.ChatAdministratorRights); op.update(value=v, name=R.choice(["private", "group", "supergroup", "channel"])); run = lambda: W.scoped_rights(T.ChatAdministratorRights(**v), op["name"])
    else:
        name = R.choice(["ChatPermissions", "ChatAdministratorRights"]); v = flags(getattr(T, name), .4); op.update(name=name, value=v, flag=R.random() < .5)
        run = lambda: [[a, b] for a, b in W.mask(getattr(T, name), pytypes.SimpleNamespace(**v), coerce=op["flag"]).items()]
    return op, run
def play(run):
    try: return js(run())
    except W.WorldLookupError as e: return f"?{e}"
    except ApiRejection as e: return f"!{int(e.error_code)} {e.description}"
    except ValueError as e: return f"#{e}"
COVERED = __import__("collections").Counter()
def world_cases():
    for _ in range(N):
        s = Spec(); declared, steps, log = [], [], []
        for _ in range(R.randrange(4, 24)):
            made = declare_op(s)
            if made is None: continue
            declared.append(made[0]); log.append(play(made[1]))
        start = R.choice([1767268800000000, 1767268800500000, 1700000000123457])
        try: w = s.b.build(datetime.datetime.fromtimestamp(0, UTC) + datetime.timedelta(microseconds=start)); state = True
        except W.WorldLookupError as e: log.append(f"?{e}"); state = None
        if state:
            log += [t.message_thread_id for t in s.b.topics] + [f"{p.poll_id}:{p.message_id}" for p in s.b.polls]
            for _ in range(R.randrange(0, 150)):
                op, run = step_op(w); got = play(run); steps.append(op); log.append(got); COVERED[op["op"] + (" refused" if isinstance(got, str) and got[:1] in "?!#" and got else "")] += 1
            state = dump_world(w)
        want = json.loads(json.dumps({"log": log, **({"state": state} if state else {})}))
        yield {"op": "world", "text": json.dumps({"start": start * 1000, "declare": declared, "steps": steps})}, want

# --- tables, rejections, floods, overrides ----------------------------------------------------------------------
from aiogram.test import rejections as RJ, flood as FL, overrides as OV, errors as ER
import aiogram.exceptions as EX
def table_cases():
    rs = [[n, r.description, r.source or "", int(r.error_code)] for n, r in RJ.ALL.items()]
    phrases = [ER.ApiRejection("x", error_code=c, retry_after=1 if c == 429 else None).prefix for c in range(100, 600)]
    limited = sorted(m.__api_method__ for m in FL.RATE_LIMITED_METHODS)
    yield {"op": "tables"}, {"rejections": rs, "delivery": [m.__name__ for m in OV.DELIVERY_METHODS], "blocked": [m.__name__ for m in OV.BLOCKED_METHODS], "limited": limited,
        "methods": [[m, getattr(M, m[0].upper() + m[1:]).__name__] for m in limited], "phrases": phrases,
        "constants": [OV.BLOCKED_BY_USER, RJ.PERTURBED_MARKER, RJ.SOURCES_CHECKED, str(int(W.BASE_DATE.timestamp())), str(W.GROUP_ANONYMOUS_BOT_ID), str(W.DEFAULT_TOPIC_ICON_COLOR)],
        "defaults": {"ordinary": dump(W.administrator_rights()), "none": dump(W.no_administrator_rights()), "permissions": dump(W.default_chat_permissions())}}
def named_cases():
    words = ["x", "", "polls", "{noun}", "a 'b' in set 'c'", "Ж", "\n", "1", "not", "Forbidden: "]
    for _ in range(N):
        r = R.choice(list(RJ.ALL.values())); text = r.format(**{f: R.choice(words) for f in ("noun", "seconds", "detail", "kind", "kinds", "file_id", "name", "charge", "user_id", "period", "shortest", "longest", "wrong", "count", "message_id", "chat_id", "url")})
        if R.random() < .2: text = mutate(text)
        text = R.choice(["Bad Request: ", "Forbidden: ", "Too Many Requests: ", "Bad Request: Unauthorized: ", "", "Flood\nOriginal description: Too Many Requests: ", "a\nOriginal description: b\nOriginal description: "]) + text
        e = EX.TelegramBadRequest(method=M.GetMe(), message=text); found = RJ.rejection_of(e)
        yield {"op": "named", "text": text}, [next((n for n, r in RJ.ALL.items() if r is found), ""), [list(x) for x in RJ.rejection_fields(e).items()], RJ.perturb(text)]
def flood_cases():
    for _ in range(N):
        one = lambda: R.choice([None, (1, 1.0), (20, 60.0), (R.randrange(1, 5), R.choice([0.5, 3.0, 10.0]))]); a, b = one(), one()
        control = FL.FloodControl(FL.RateLimits(per_chat=a and FL.RateLimit(*a), per_group=b and FL.RateLimit(*b))); now = R.choice([0.0, R.random() * 1000]); steps, want = [], []
        for _ in range(R.randrange(1, 30)):
            now += R.choice([0.0, 0.1, 1.0, R.random() * 5, 9.0, 60.0]); chat = R.choice([1, -1]); kind = "private" if chat == 1 else R.choice(["group", "supergroup", "channel"]); n = R.choice([0, 0, 1, 1, 3, 10])
            if n: control.record(chat, kind, now, n); want.append(len(control.sent[chat]))
            else: want.append(control.retry_after(chat, kind, now) or 0)
            steps.append([chat, kind, now, n])
        yield {"op": "floods", "text": json.dumps({"per_chat": a, "per_group": b, "steps": steps})}, want
def rule_cases():
    w = W.World(bot_user=W.UserState(id=42, is_bot=True)); w.users[1] = W.UserState(id=1, username="alice"); w.users[2] = W.UserState(id=2, username="bob"); w.chats[-5] = W.ChatState(id=-5, type="supergroup", username="team")
    resolve = lambda v: BotTestEnvironment.resolve_addressing(pytypes.SimpleNamespace(world=w), v)
    classes = ["TelegramBadRequest", "TelegramForbiddenError", "TelegramNotFound", "TelegramConflictError", "TelegramUnauthorizedError", "TelegramServerError", "RestartingTelegram", "TelegramEntityTooLarge", "TelegramNetworkError", "TelegramAPIError", "TelegramRetryAfter", "TelegramMigrateToChat"]
    who = [1, 2, -5, "@alice", "alice", "@bob", "@team", "@nobody"]; texts = ["hi", "night falls", "it's"]
    need = {"SendMessage": ["chat_id", "text"], "SendPhoto": ["chat_id", "photo"], "ForwardMessage": ["chat_id", "from_chat_id", "message_id"], "SendGift": ["gift_id"], "GetMe": []}
    def field(n): return R.choice(who) if n in ("chat_id", "from_chat_id") else R.choice(texts) if n in ("text", "photo", "caption") else "g" if n == "gift_id" else R.choice([1, 2])
    for _ in range(N):
        reg, handles, ops, want = OV.OverrideRegistry(), [], [], []
        for _ in range(R.randrange(1, 25)):
            k = R.choice(["on", "on", "call", "call", "call", "block", "cancel"]) if R.random() < .5 else "call"; name = R.choice(["SendMessage"] * 3 + list(need))
            if k == "on":
                optional = {"SendMessage": ["message_thread_id"], "SendPhoto": ["caption"], "SendGift": ["chat_id", "user_id"]}.get(name, [])
                keys = R.sample(need[name] + optional + ["chat_di"] * (R.random() < .05), R.randrange(0, min(3, len(need[name])) + 1)) if need[name] else []
                fs = [[n, R.choice([None, field(n)]) if n in optional else field(n)] for n in keys]; op = {"op": "on", "method": name, "fields": fs, "times": R.choice([None, None, 0, 1, 2])}
                if "text" in need[name] and R.random() < .2: op["contains"] = ["text", "night"]
                if "chat_id" in need[name] and R.random() < .2: op["one_of"] = ["chat_id", R.sample(who, 2)]
                kind = R.choice(["", *classes]); op["kind"] = kind; op["message"] = R.choice([None, "Forbidden: mine"]); op["value"] = None if kind else R.choice(["canned", True, {"a": [1]}])
                try:
                    b = OV.OverrideBuilder(reg, getattr(M, name), **dict(map(tuple, fs)))
                    if "contains" in op: b.where(named_test("text contains 'night'", lambda c: "night" in (c.text or "")))
                    if "one_of" in op: b.where(named_test("chat_id in [" + ", ".join(map(repr, op["one_of"][1])) + "]", lambda c, v=op["one_of"][1]: c.chat_id in v))
                    shown = b.matcher().describe()
                    if not kind: b.returns(op["value"], times=op["times"])
                    elif kind in ("TelegramRetryAfter", "TelegramMigrateToChat"):  # Python wants these whole; their wording then names the instance's own method
                        b.raises(Late(getattr(EX, kind), op["message"] or "Bad Request: test error", {"retry_after": 7} if kind.endswith("After") else {"migrate_to_chat_id": -100}), times=op["times"])
                    else: b.raises(getattr(EX, kind), op["message"], times=op["times"])
                    handles.append(b); want.append(shown)
                except TypeError as e: want.append("#" + str(e).replace("`.where(lambda call: ...)`", "`.when(name)`"))
            elif k == "block":
                op = {"op": "block", "n": R.choice([1, 2, -5]), "message": R.choice([None, "Forbidden: gone"])}; handles.append(OV.block_chat(reg, op["n"], op["message"])); want.append(len(reg.rules))
            elif k == "cancel":
                op = {"op": "cancel", "n": R.randrange(4)}
                if op["n"] < len(handles): handles[op["n"]].cancel()
                want.append(len(reg.rules))
            else:
                extra = {"SendMessage": ["message_thread_id"], "SendPhoto": ["caption"], "SendGift": ["chat_id", "user_id"]}.get(name, []); fs = [[n, field(n)] for n in need[name] + [n for n in extra if R.random() < .5]]
                op = {"op": "call", "method": name, "fields": fs}; call = getattr(M, name)(**dict(map(tuple, fs))); out = reg.take(call, resolve)
                try:
                    if out is None: want.append("-")
                    elif isinstance(out.error, Late): raise out.error.build(call)
                    else: want.append(out.apply(call))
                except EX.TelegramAPIError as e: want.append(f"!{type(e).__name__} {e.message}")
            ops.append(op)
        want.append(reg.describe_unfired())
        yield {"op": "rules", "text": json.dumps(ops)}, want
def named_test(name, f): f.__qualname__ = name; return f
class Late(EX.TelegramAPIError):
    def __init__(self, cls, message, extra): super().__init__(M.GetMe(), message); self.cls, self.text, self.extra = cls, message, extra
    def build(self, call): return self.cls(method=call, message=self.text, **self.extra)

PARTS = {"tables": table_cases, "named": named_cases, "floods": flood_cases, "rules": rule_cases, "world": world_cases, "rich": rich_cases, "synth": synth_cases, "passed": passed_cases, "modes": mode_cases, "markup": markup_cases, "commands": command_cases}
def first_difference(w, g, job):
    """Where two lives of a world part: the step, or the piece of the state."""
    for i, (a, b) in enumerate(zip(w["log"], g["log"])):
        if a != b: ops = job["declare"] + ["-"] * (len(w["log"]) - len(job["declare"]) - len(job["steps"])) + job["steps"]; return {"step": ops[i], "answer": a}, {"answer": b}
    def dig(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted({*a, *b}):
                if a.get(k) != b.get(k): return dig(a.get(k), b.get(k), path + [k])
        if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y: return dig(x, y, path + [i])
        return {"at": path, "is": a}, {"is": b}
    return dig(w.get("state"), g.get("state"), [])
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
        if PART == "world" and isinstance(g, dict) and g.get("state") is None: g.pop("state", None)
        if num(g) != num(w): bad.append((j, w, g))
        elif isinstance(w, str) and w.startswith("!"): refused += 1
    print(f"{PART}: {len(jobs)} cases, {len(lines)} answered, {len(lines) - len(bad)} equal ({refused} refused by both), {len(bad)} differ")
    if COVERED and os.environ.get("STEPS"): print("  steps:", ", ".join(f"{k} {v}" for k, v in sorted(COVERED.items())))
    if SKIPPED: print(f"  {len(SKIPPED)} more that only Python refuses, in {len(set(SKIPPED))} fields")
    bad.sort(key=lambda b: len(json.dumps(b[0])))
    for j, w, g in bad[:int(os.environ.get("SHOW", 5))]:
        if PART == "world" and isinstance(g, dict): w, g = first_difference(num(w), num(g), json.loads(j["text"]))
        if PART == "tables" and isinstance(g, dict): w, g = {k: w[k] for k in w if num(w[k]) != num(g.get(k))}, {k: g[k] for k in g if num(w.get(k)) != num(g[k])}
        print("-- in  ", json.dumps(j, ensure_ascii=False)[:1500]); print("   want", json.dumps(w, ensure_ascii=False)[:1500]); print("   got ", json.dumps(g, ensure_ascii=False)[:1500])
    sys.exit(1 if bad or len(lines) != len(jobs) else 0)
main()
