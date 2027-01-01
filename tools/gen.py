"""Generate the Bot API layer (types, unions, methods, enums, Bot.* and shortcuts) from api.json."""
import json, os, re, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
D = json.load(open(os.path.join(HERE, "api.json")))
SHORT = json.load(open(os.path.join(HERE, "shortcuts.json"))) if os.path.exists(os.path.join(HERE, "shortcuts.json")) else {}
TY = {t["name"]: t for t in D["types"]}; UN = {u["name"]: u for u in D["unions"]}
UN["MessageOrBoolUnion"] = {"name": "MessageOrBoolUnion", "disc": None, "members": [{"k": "obj", "n": "Message"}, {"k": "bool"}]}
HAND_UNIONS = {"ChatIdUnion", "DateTimeUnion", "InputFileUnion"}
KEYWORDS = set("type from test region self true false fail try provide scope fork all race quote race_ok with_timeout assert if else match for while loop let fn struct enum return break continue move mut view const recur namespace is as in where needs fails catch extern service layer bundle default trait impl linear defer copy errdefer shareable pub priv prop buf simd dyn use requires ensures".split())

def ident(n): return "r#" + n if n in KEYWORDS else n
def snake(n): return re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", "_", n).lower()
def s(v): return json.dumps(v, ensure_ascii=False).replace("$", "$$")
def fixu(t):
    if t["k"] == "union" and t["n"].startswith("?"): t["n"] = "MessageOrBoolUnion"
    if "of" in t: fixu(t["of"])
for m in D["types"] + D["methods"]:
    for f in m["fields"]: fixu(f["t"])
for m in D["methods"]: fixu(m["returns"])

# --- inline-recursion analysis -------------------------------------------------------------
def inline(t):  # nominal types stored inline in a value of type t
    return [t["n"]] if t["k"] in ("obj", "union") else []
G = {n: [x for f in t["fields"] for x in inline(f["t"])] for n, t in TY.items()}
for n, u in UN.items(): G[n] = [x for m in u["members"] for x in inline(m)]
def reach(a):
    seen, st = set(), list(G.get(a, []))
    while st:
        x = st.pop()
        if x not in seen: seen.add(x); st += G.get(x, [])
    return seen
REACH = {n: reach(n) for n in G}
def cyclic(owner, t): return t["k"] in ("obj", "union") and owner in TY and owner in REACH.get(t["n"], ()) | {t["n"]}

def ty(t, owner=None, ns="aiogram.types."):
    k = t["k"]
    if k in ("bool", "i64", "f64", "str"): return k
    if k == "datetime": return ns + "DateTime"
    if k == "timedelta": return "std.time.Duration"
    if k == "inputfile": return ns + "InputFile"
    if k in ("obj", "union"): return f"{ns}Ref<{ns}{t['n']}>" if cyclic(owner, t) else ns + t["n"]
    if k == "list": return f"Vec<{ty(t['of'], None, ns)}>"
    if k == "opt":
        o = t["of"]
        return f"Option<{ns}Ref<{ns}{o['n']}>>" if o["k"] in ("obj", "union") and o["n"] not in HAND_UNIONS else f"Option<{ty(o, None, ns)}>"
    if k == "def":
        o = t["of"]
        return f"{ns}Def<{ns}Ref<{ns}{o['n']}>>" if o["k"] in ("obj", "union") else f"{ns}Def<{ty(o, None, ns)}>"
    raise ValueError(t)

# --- which types must be walked before sending ------------------------------------------------
NEED = {"InputFileUnion", "DateTimeUnion"}
def needs(t):
    return t["k"] in ("def", "inputfile") or (t["k"] in ("obj", "union") and t["n"] in NEED) or ("of" in t and needs(t["of"]))
while True:
    add = {n for n, x in TY.items() if n not in NEED and any(needs(f["t"]) for f in x["fields"])} | {n for n, u in UN.items() if n not in NEED and any(needs(m) for m in u["members"])}
    if not add: break
    NEED |= add

def doc(text, ind=""):
    text = (text or "").strip()
    return "".join(f"{ind}/// {l}".rstrip() + "\n" for l in text.split("\n")) if text else ""

def field(f, owner, ns):
    t, d = f["t"], f["d"]
    at = []
    if f["wire"] != f["name"]: at.append(f"rename: {s(f['wire'])}")
    if t["k"] == "opt": at.append("omit_empty: true")
    out = doc(f["doc"], "    ") + (f"    @std.Json({', '.join(at)})\n" if at else "") + f"    pub {ident(f['name'])}: {ty(t, owner, ns)}"
    return out + default(f) + ",\n"
def lit(v):
    if isinstance(v, bool): return "true" if v else "false"
    return str(v) if isinstance(v, (int, float)) else s(v)

PY_DEFAULT = {"parse_mode", "disable_notification", "protect_content", "allow_sending_without_reply", "link_preview", "link_preview_is_disabled",
  "link_preview_prefer_small_media", "link_preview_prefer_large_media", "link_preview_show_above_text", "show_caption_above_media"}
def prep(t, e, dn, owner, ns):
    """Expression that prepares `e` (moved) of IR type t, or None when nothing is to be done."""
    k = t["k"]
    if k == "def":
        r = f"aiogram.types.Def.resolve(move {e}, p.defaults.{dn})"
        o = t["of"]
        if not needs(o): return r
        # The value itself (the bot-wide one included) can hold defaults: prepare it too.
        return f"match {r} {{ .Value(v) => .Value(aiogram.types.Ref.new({ns}{o['n']}.prepare(aiogram.types.Ref.into_inner(move v), mut p))), .Default | .None => .None }}"
    if not needs(t): return None
    if k == "inputfile": return f"aiogram.types.InputFile.attach(move {e}, mut p)"
    if k in ("obj", "union"):
        q = f"{ns}{t['n']}.prepare"
        return f"aiogram.types.Ref.new({q}(aiogram.types.Ref.into_inner(move {e}), mut p))" if cyclic(owner, t) else f"{q}(move {e}, mut p)"
    if k == "opt":
        o = t["of"]
        if o["k"] in ("obj", "union") and o["n"] not in HAND_UNIONS:
            b = f"aiogram.types.Ref.new({ns}{o['n']}.prepare(aiogram.types.Ref.into_inner(move v), mut p))"
        else: b = prep(o, "v", None, None, ns)
        return f"match move {e} {{ .Some(v) => .Some({b}), .None => .None }}"
    if k == "list": return f"[{prep(t['of'], 'v', None, None, ns)} for v in move {e}]"
    raise ValueError(t)

def struct(m, ns_self, ns, derive="std.Json, Eq"):
    o = doc(m["doc"]) + f"@derive({derive})\npub struct {m['name']} {{\n"
    fs = m["fields"]
    o += "".join(field(f, m["name"], ns) for f in fs) + "}\n"
    return o

def prepare_fn(m, ns):
    body = ""
    for f in m["fields"]:
        n = f"x.{ident(f['name'])}"
        p = prep(f["t"], n, (f["d"] or {}).get("default"), m["name"], ns)
        if p: body += f"    {n} = {p}\n"
    return f"\n/// Resolves bot defaults, collects files to upload and converts relative dates before sending.\npub fn {m['name']}.prepare(move x: {m['name']}, mut p: aiogram.types.Prepare) -> {m['name']} {{\n{body}    move x\n}}\n"

def vname(u, n):
    base = u["name"][:-5]
    base = {"Media": "InputMedia", "InputPollMedia": "InputMedia", "InputPollOptionMedia": "InputMedia", "InputRichMessageMedia": "InputMedia", "ResultChatMember": "ChatMember", "ResultMenuButton": "MenuButton"}.get(base, base)
    if n.startswith(base) and n != base: return n[len(base):]
    if base == "InputMessageContent": return re.sub(r"^Input|MessageContent$", "", n)
    return n
PRIM = {"bool": "Bool", "i64": "Int", "str": "Text"}
def variants(u):
    return [(vname(u, m["n"]), m) if m["k"] in ("obj", "union") else ("List", m) if m["k"] == "list" else (PRIM[m["k"]], m) for m in u["members"]]
def literal(t, wire):
    for f in TY[t]["fields"]:
        if f["wire"] == wire:
            if "lit" in f["t"]: return f["t"]["lit"]
            if f["d"] and isinstance(f["d"].get("v"), str): return f["d"]["v"]
    return None

def union(u):
    n = u["name"]; vs = variants(u)
    o = f"/// One of: {', '.join(m.get('n', m['k']) for _, m in vs)}.\n@derive(Eq)\npub enum {n} {{\n" + "".join(f"    {v}({ty(m)}),\n" for v, m in vs) + "}\n"
    o += f"\nimpl std.Json for {n} {{\n    fn to_json(x: Self, mut out: [u8], mut at: u64) {{\n        match x {{\n"
    o += "".join(f"            .{v}(v) => std.Json.to_json(v, mut out, mut at),\n" for v, _ in vs) + "        }\n    }\n"
    o += "    fn from_json(bytes: [u8], mut at: u64) -> Self fails { std.json.Bad } { std.Json.from_json_at(bytes, mut at, 0)? }\n"
    o += "    fn from_json_at(bytes: [u8], mut at: u64, depth: u64) -> Self fails { std.json.Bad } {\n"
    prims = [(v, m) for v, m in vs if m["k"] not in ("obj", "union")]
    objs = [(v, m) for v, m in vs if m["k"] in ("obj", "union")]
    dec = lambda v: f".{v}(std.Json.from_json_at(bytes, mut at, depth)?)"
    for v, m in prims:
        tok = {"str": "'\"'", "list": "'['"}.get(m["k"])
        cond = f"aiogram.types.json_head(bytes, at) == {tok}" if tok else "aiogram.types.json_head(bytes, at) is 't' | 'f'" if m["k"] == "bool" else None
        if m["k"] == "bool": cond = "aiogram.types.json_is_bool(bytes, at)"
        o += f"        if {cond} {{ return {dec(v)} }}\n"
    if len(objs) == 1: o += f"        {dec(objs[0][0])}\n"
    elif n == "MaybeInaccessibleMessageUnion":
        o += f"        if aiogram.types.json_int_field(bytes, at, \"date\") == .Some(0) {{ {dec('InaccessibleMessage')} }} else {{ {dec('Message')} }}\n"
    elif u["disc"]:
        key = u["disc"] if u["disc"] != "callable" else "type"
        o += f"        match aiogram.types.json_tag(bytes, at, {s(key)})? {{\n"
        seen = set()
        for v, m in objs:
            l = literal(m["n"], key); assert l and l not in seen, (n, v, l); seen.add(l)
            o += f"            {s(l)} => {dec(v)},\n"
        o += f"            _ => fail aiogram.types.json_bad_tag(at, {s(key)}, {s(n)}),\n        }}\n"
    else:
        key = "type" if any(literal(m["n"], "type") for _, m in objs) else "status"
        o += f"        let probe = aiogram.types.JsonProbe.read(bytes, at, {s(key)})?\n        let best: u64 = 0\n        let pick: u64 = {len(objs)}\n"
        for i, (v, m) in enumerate(objs):
            fs = TY[m["n"]]["fields"]; l = literal(m["n"], key)
            req = [f["wire"] for f in fs if f["d"] is None]
            o += f"        aiogram.types.JsonProbe.offer(probe, {i}, {s(l or '')}, {json.dumps(req)}, {json.dumps([f['wire'] for f in fs])}, mut best, mut pick)\n"
        o += "        match pick {\n" + "".join(f"            {i} => {dec(v)},\n" for i, (v, _) in enumerate(objs))
        o += f"            _ => fail aiogram.types.json_bad_tag(at, {s(key)}, {s(n)}),\n        }}\n"
    o += f"    }}\n    fn absent() -> Self fails {{ std.json.Bad }} {{ fail aiogram.types.json_missing({s(n)}) }}\n}}\n"
    if n in NEED:
        o += f"\npub fn {n}.prepare(move x: {n}, mut p: aiogram.types.Prepare) -> {n} {{\n    match move x {{\n"
        for v, m in vs: o += f"        .{v}(v) => .{v}({prep(m, 'v', None, None, 'aiogram.types.') or 'move v'}),\n"
        o += "    }\n}\n"
    return o

# --- shortcuts such as Message.answer -----------------------------------------------------------
API = {m["api"]: m for m in D["methods"]}
EXPR = {  # Python fill expression -> (Blood expression, IR kind, optional?)
    "self.chat.id": ("m.chat.id", "i64", False), "self.id": ("m.id", None, False),
    "self.business_connection_id": ("m.business_connection_id", "str", True),
    "self.as_reply_parameters()": ("m.as_reply_parameters()", "obj", False),
    "self.as_ephemeral_message_parameters()": ("m.as_ephemeral_message_parameters()", "obj", True),
    "self.message_thread_id if self.is_topic_message else None": ("(if m.is_topic_message == .Some(true) { m.message_thread_id } else { .None })", "i64", True),
    "self.direct_messages_topic.topic_id if self.direct_messages_topic else None": ("(match m.direct_messages_topic { .Some(t) => .Some(Ref.view(t).topic_id), .None => .None })", "i64", True),
    "self.user_chat_id": ("m.user_chat_id", "i64", False), "self.message_id": ("m.message_id", "i64", False),
    "self.receiver_user.id": ("receiver_user_id", "i64", False), "self.ephemeral_message_id": ("ephemeral_message_id", "i64", False),
    "self.from_user.id": ("m.from_user.id", "i64", False), "self.query_id": ("query_id", "str", False),
    "self.file_id": ("m.file_id", "str", False), "self.guest_query_id": ("guest_query_id", "str", False), "None": (".None", None, True)}
import ast
def guards(code):
    out = ""
    for a in ast.parse(code).body:
        name = a.test.left.attr; msg = s(a.msg.value)
        if name == "chat": continue  # `chat` is a required field
        if isinstance(a.test.ops[0], ast.Is): out += f"    if m.{name} is .Some(_) {{ fail .Misuse {{ message: {msg} }} }}\n"
        elif name == "receiver_user": out += f"    let receiver_user_id = match m.receiver_user {{ .Some(u) => Ref.view(u).id, .None => fail .Misuse {{ message: {msg} }} }}\n"
        else: out += f"    let {name} = match m.{name} {{ .Some(v) => v.clone(), .None => fail .Misuse {{ message: {msg} }} }}\n"
    return out
def filled(f, e, owner):
    x, k, optional = EXPR[e]
    if k is None and e == "self.id": k = next(g["t"]["k"] for g in TY[owner]["fields"] if g["name"] == "id")
    t = f["t"]; opt = t["k"] == "opt"; inner = t["of"] if opt else t
    if e == "None": return ".None"
    if k == "obj": return x if optional else f".Some(Ref.new({x}))" if opt else x
    if inner["k"] == "union" and inner["n"] == "ChatIdUnion":
        assert not optional, (f, e); x = f"ChatIdUnion.Id({x})"
    elif k == "str": x += ".clone()"
    if optional: assert opt, (f, e); return x
    return f".Some({x})" if opt else x
def default(f):
    """` = ..` of a field or an argument with a default, in Python's words."""
    t, d = f["t"], f["d"]
    if d is None: return ""
    if "default" in d: return " = .Default"
    if t["k"] == "opt": return " = .None" if d["v"] is None else f" = .Some({lit(d['v'])})"
    if t["k"] == "def": return " = .None" if d["v"] is None else " = .Default"
    if d["v"] is None: raise ValueError(f)
    return " = " + lit(d["v"])
def options_name(owner, name): return owner + "".join(w.capitalize() for w in name.split("_")) + "Options"
def parameters(a):
    """Required and optional arguments of a shortcut: those of the method, without the filled and the ignored ones."""
    fs = [f for f in API[a["method"]]["fields"] if f["name"] not in a["fill"] and f["name"] not in a["ignore"]]
    return [f for f in fs if f["d"] is None], [f for f in fs if f["d"] is not None]
def shortcut(owner, name, a):
    """Python's keyword arguments are the fields of a last argument, which Blood lets a caller name one by one."""
    m = API[a["method"]]; g = guards(a["code"]); need, opt = parameters(a); opts = options_name(owner, name); o = ""
    if opt:
        o = f"/// The optional arguments of [[{owner}.{name}]].\n@derive(Eq)\npub struct {opts} {{\n"
        o += "".join(doc(f["doc"], "    ") + f"    pub {ident(f['name'])}: {ty(f['t'], m['name'])}{default(f)},\n" for f in opt) + "}\n\n"
    args = "".join(f", move {ident(f['name'])}: {ty(f['t'], m['name'])}" for f in need) + (f", move extra: {opts} = {opts} {{}}" if opt else "")
    o += f"/// Shortcut for [[aiogram.methods.{m['name']}]] with {', '.join('`'+k+'`' for k in a['fill'])} filled in.\n"
    o += f"pub fn {owner}.{ident(name)}(m: {owner}{args}) -> aiogram.methods.{m['name']}" + (" fails { aiogram.Error }" if g else "") + " {\n" + g
    o += f"    aiogram.methods.{m['name']} {{\n" + "".join(f"        {ident(f['name'])}: move {ident(f['name'])},\n" for f in need)
    o += "".join(f"        {ident(f['name'])}: move extra.{ident(f['name'])},\n" for f in opt)
    byname = {f["name"]: f for f in m["fields"]}
    o += "".join(f"        {ident(k)}: {filled(byname[k], str(v), owner)},\n" for k, v in a["fill"].items()) + "    }\n}\n\n"
    return o

# --- events ------------------------------------------------------------------------------------
EVT = {f["name"]: f["t"]["of"]["n"] for f in TY["Update"]["fields"] if f["name"] != "update_id"}
def events():
    o = "/// Name of the update's event, such as `message`; `.None` when this version doesn't know it.\npub fn Update.event_type(u: Update) -> Option<str> {\n"
    o += "".join(f"    if u.{e} is .Some(_) {{ return .Some({s(e)}) }}\n" for e in D["events"]) + "    .None\n}\n\n"
    o += "/// The type of content in the message, one of [[aiogram.enums.ContentType]].\npub fn Message.content_type(m: Message) -> str {\n"
    mf = {f["name"]: f["t"] for f in TY["Message"]["fields"]}
    for a, c in D["content_types"]:
        t = mf[a]["of"]["k"]
        cond = f"m.{a} is .Some(v) && " + {"str": "v.len() > 0", "list": "v.len() > 0", "i64": "v != 0", "bool": "v"}.get(t, "true")
        if t not in ("str", "list", "i64", "bool"): cond = f"m.{a} is .Some(_)"
        o += f"    if {cond} {{ return aiogram.enums.ContentType.{c} }}\n"
    o += "    aiogram.enums.ContentType.UNKNOWN\n}\n"
    write("types/events.blood", "aiogram.types", o)
    c, groups = "", collections.OrderedDict()
    for e in D["events"]: groups.setdefault(EVT[e], []).append(e)
    for t, es in groups.items():
        n = snake(t)
        c += f"/// The event being handled, when it is a `{t}` ({', '.join(es)}); fails with `.Misuse` otherwise.\npub fn Context.{n}(c: Context) -> view types.{t} from {{ c }} fails {{ Error }} {{\n"
        for e in es: c += f"    if c.event_type == {s(e)} && c.update.{e}.view_of() is .Some(v) {{ return types.Ref.view(v) }}\n"
        c += f"    fail .Misuse {{ message: \"the event is `${{c.event_type}}`, not a {t}\" }}\n}}\n\n"
    write("dispatcher/context_events.blood", "aiogram", c)
    r = "/// Groups handlers, filters and middlewares, and can include other routers.\n///\n/// It is plain data: handlers, middlewares and custom filters are names that the program's\n/// [[App]] turns into calls.\npub struct Router {\n    /// Name for debugging.\n    pub name: str = \"router\",\n"
    r += "".join(f"    pub {e}: Observer = Observer {{}},\n" for e in D["events"])
    r += "    /// Errors raised by handlers (`router.errors`).\n    pub error: Observer = Observer {},\n    pub startup: Vec<str> = [],\n    pub shutdown: Vec<str> = [],\n    pub sub_routers: Vec<Router> = [],\n    /// Events of your own by name, see [[Router.observe]].\n    pub custom: Map<str, Observer> = Map.new(),\n}\n\n"
    r += "/// The observer of one event type, such as `message`, `error` or one of your own\n/// (`router.observers.get(name)`).\npub fn Router.observer(r: Router, event_type: str) -> Option<view Observer> from { r } {\n    match event_type {\n" + "".join(f"        {s(e)} => .Some(r.{e}),\n" for e in D["events"] + ["error"]) + "        _ => r.custom.get_view(event_type),\n    }\n}\n"
    r += "/// Changes the observer of an event type: `r.observe(\"message\") { mut o => o.register(\"start\") }`. An\n/// unknown name makes an event of your own, which [[Router.propagate_custom_event]] offers to the handlers\n/// (`router.observers[\"custom-event\"] = TelegramEventObserver(..)`).\n"
    r += "pub fn Router.observe(mut r: Router, event_type: str, change: (mut Observer) -> ()) {\n    match event_type {\n" + "".join(f"        {s(e)} => change(mut r.{e}),\n" for e in D["events"] + ["error"])
    r += "        _ => {\n            let o = r.custom.shift_remove(event_type) ?? Observer {}\n            change(mut o)\n            r.custom.insert(event_type.clone(), move o)\n        },\n    }\n}\n\n"
    r += "/// Every event type a router can observe, `error` last.\npub fn event_types() -> Vec<str> {\n    [" + ", ".join(s(e) for e in D["events"] + ["error"]) + "]\n}\n"
    write("dispatcher/router_events.blood", "aiogram", r)

HEAD = "// Code generated by tools/gen.py from aiogram {} (Bot API {}). Do not edit.\n".format(D["version"], D["api_version"])
def write(path, ns, body):
    p = os.path.join(ROOT, "aiogram", "src", path); os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(f"{HEAD}namespace {ns}\n\n{body}")

def main():
    for t in D["types"]:
        write(f"types/{snake(t['name'])}.blood", "aiogram.types", struct(t, None, "aiogram.types.") + (prepare_fn(t, "aiogram.types.") if t["name"] in NEED else ""))
    for n, u in UN.items():
        if n not in HAND_UNIONS: write(f"types/{snake(n)}.blood", "aiogram.types", union(u))
    for owner, al in SHORT.items():
        write(f"types/{snake(owner)}_shortcuts.blood", "aiogram.types", "".join(shortcut(owner, k, a) for k, a in al.items()))
    events()
    bot = ""
    for m in D["methods"]:
        ret = ty(m["returns"]); n = m["name"]
        b = struct(m, None, "aiogram.types.") + prepare_fn(m, "aiogram.types.")
        b += f"\nimpl aiogram.methods.TelegramMethod for {n} {{\n    fn api_method(_x: Self) -> str {{ {s(m['api'])} }}\n    fn prepared(move x: Self, mut p: aiogram.types.Prepare) -> Self {{ {n}.prepare(move x, mut p) }}\n}}\n"
        b += f"\n/// Sends this request through `bot`, the counterpart of `await method` in Python.\npub fn {n}.emit(move x: {n}, bot: aiogram.Bot) -> {ret} needs {{ aiogram.client.Session, std.sys.Clock }} fails {{ aiogram.Error }} {{\n    aiogram.Bot.call<{n}, {ret}>(bot, move x)?\n}}\n"
        write(f"methods/{snake(n)}.blood", "aiogram.methods", b)
        bot += doc(m["doc"]) + f"pub fn Bot.{snake(n)}(bot: Bot, move request: aiogram.methods.{n}{" = aiogram.methods." + n + " {}" if all(f["d"] is not None for f in m["fields"]) else ""}) -> {ret} needs {{ aiogram.client.Session, std.sys.Clock }} fails {{ aiogram.Error }} {{\n    Bot.call<aiogram.methods.{n}, {ret}>(bot, move request)?\n}}\n\n"
    write("client/bot_methods.blood", "aiogram", bot)
    eb = ""
    for e in D["enums"]:
        t = "i64" if e["int"] else "str"
        eb += doc(e["doc"]) + f"@derive(Copy)\npub struct {e['name']} {{}}\n"
        eb += "".join(f"pub const {e['name']}.{k}: {t} = {lit(v)}\n" for k, v in e["members"])
        eb += f"/// Every member as `(name, value)`, in declaration order.\npub fn {e['name']}.members() -> Vec<(str, {t})> {{\n    [{', '.join(f'({s(k)}, {lit(v)})' for k, v in e['members'])}]\n}}\n\n"
    write("enums/enums.blood", "aiogram.enums", eb)
    print(len(NEED), "types need preparing;", sum(cyclic(n, f["t"]) for n, t in TY.items() for f in t["fields"]), "required fields boxed for recursion")
if __name__ == "__main__": main()
