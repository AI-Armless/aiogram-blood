"""Differential test of the text utilities: random inputs go through Python aiogram and the port.

usage: diff_text.py [cases per op] [seed] [op ...]
DIFF_TEXT names the host binary (target/diff_text). PYLIB is a directory with `cryptography`, which the
signature check needs; without it that op is skipped, and said so. BREAK=1 spoils one answer per op.
"""
import base64, datetime, hashlib, hmac, json, os, pathlib, random, re, subprocess, sys, tempfile, urllib.parse
if os.environ.get("PYLIB"): sys.path.insert(0, os.environ["PYLIB"])
H = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 200
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
ONLY = set(sys.argv[3:])
# The random object generator of diff_api.py, without running its main().
ARGV, sys.argv = sys.argv, ["diff_api.py", "1", str(SEED)]
G = {"__file__": os.path.join(H, "diff_api.py"), "__name__": "gen"}
exec(compile(open(os.path.join(H, "diff_api.py")).read().split("jobs, want = ")[0], "diff_api.py", "exec"), G)
sys.argv = ARGV
obj, TY = G["obj"], G["TY"]
R = random.Random(SEED); G["R"].seed(SEED)

import aiogram.types as T, aiogram.utils.formatting as F, aiogram.utils.link as L, aiogram.utils.markdown as MD
from aiogram import Bot
from aiogram.filters.callback_data import CallbackData
from aiogram.client.default import Default, DefaultBotProperties
from aiogram.client.session.aiohttp import _redact
from aiogram.client.telegram import SimpleFilesPathWrapper
from yarl import URL
from aiogram.methods import SendMessage
from aiogram.utils import auth_widget, keyboard, media_group, serialization, text_decorations as TD, web_app
from pydantic import ValidationError
from babel import Locale, UnknownLocaleError, localedata
import warnings; warnings.simplefilter("ignore")

BITS = ["a", "b ", "привет", "😀", "👩‍💻", "é", "\n", "\r", "\t", " ", "_", "*", "[x](y)", "`", "<b>", "&amp;", '"', "'", "\\", "\u2028", "#tag", "$", ">", "|", "{}", ".", "!", "𝔘", "日本", "\x07", "\u200b", "0", "~"]
def text(n=8): return "".join(R.choice(BITS) for _ in range(R.randrange(0, n)))
KINDS = ["bold", "italic", "underline", "strikethrough", "spoiler", "code", "pre", "text_link", "text_mention", "custom_emoji", "blockquote", "expandable_blockquote", "date_time",
         "mention", "hashtag", "cashtag", "bot_command", "url", "email", "phone_number", "bank_card_number", "ton_address", "unknown_kind"]
def person(): return {"id": R.choice([1, 42, 2**40]), "is_bot": R.random() < .5, "first_name": text(4) or "A", **({"last_name": text(3)} if R.random() < .5 else {}),
                      **({"username": "u"} if R.random() < .3 else {}), **({"is_premium": True} if R.random() < .3 else {})}
def entity(size, broken):
    k = R.choice(KINDS); e = {"type": k}
    lo, hi = (-3, size + 4) if broken else (0, size)
    e["offset"] = R.randint(lo, hi); e["length"] = R.randint(-2 if broken else 0, max(0, hi - max(e["offset"], 0)))
    keep = lambda: not broken or R.random() < .85
    if k == "pre" and R.random() < .6: e["language"] = R.choice(["python", "c++", "a b", "x`", "", "ж", "a\x1cb", "q\"<"])
    if k == "text_link" and keep(): e["url"] = R.choice(["https://e.x/a_(b)?c=1&d=2", "tg://user?id=1", "a)\\b", '"><i>'])
    if k == "text_mention" and keep(): e["user"] = person()
    if k == "custom_emoji" and keep(): e["custom_emoji_id"] = R.choice(["5368324170671202286", "a b&c", "~é"])
    if k == "date_time" and keep():
        e["unix_time"] = R.choice([0, 42, -5, 1704067200])
        if R.random() < .5: e["date_time_format"] = R.choice(["yMd", "", "r&x"])
    return e
def units(s): return len(s.encode("utf-16-le")) // 2
def marked(clean=.5):
    s = text(12); broken = R.random() > clean; out = []
    for _ in range(R.randrange(0, 6)):
        e = entity(units(s), broken)
        if not broken:  # whole characters, so that most cases get past the decoder
            edge = [0]
            for c in s: edge.append(edge[-1] + units(c))
            a, b = sorted((R.choice(edge), R.choice(edge))); e["offset"], e["length"] = a, b - a
        out.append(e)
    return {"text": s, "entities": out}
def plain(o):
    if isinstance(o, dict): return {k: plain(v) for k, v in o.items() if v is not None and not isinstance(v, Default)}
    if isinstance(o, (list, tuple)): return [plain(v) for v in o]
    return o
def dump(m): return None if m is None else plain(m.model_dump(by_alias=True, warnings=False))
class Invalid(Exception):
    """A ValidationError whose text is compared."""
class OnlyClass(Exception):
    """An exception whose text isn't compared."""
    def __init__(self, e): self.name = type(e).__name__
def err(e):
    if isinstance(e, Invalid): return f"!ValidationError: {e}"
    if isinstance(e, ValidationError): e = OnlyClass(e)
    return "!?" + e.name if isinstance(e, OnlyClass) else f"!{type(e).__name__}: {e}"
def shown(f):
    try: return f()
    except Exception as e: return err(e)

def gen_unparse():
    a = marked(); a["html"] = R.random() < .5
    d = TD.html_decoration if a["html"] else TD.markdown_decoration
    return a, lambda: d.unparse(a["text"], [T.MessageEntity(**e) for e in a["entities"]])
def gen_extract():
    a = marked(.3); a["entities"] = [entity(units(a["text"]), R.random() < .7)]
    return a, lambda: T.MessageEntity(**a["entities"][0]).extract_from(a["text"])
def rendered(t):
    s, es = t.render()
    return [[s, [dump(e) for e in es]], [shown(t.as_html), shown(t.as_markdown)], [t.as_pretty_string(), t.as_pretty_string(indent=True)], len(t)]
SIMPLE = ["Text", "Bold", "Italic", "Underline", "Strikethrough", "Spoiler", "Code", "BlockQuote", "ExpandableBlockQuote", "BotCommand", "Url", "Email", "PhoneNumber", "BankCardNumber", "TonAddress"]
def element(depth=0):
    k = R.choice(SIMPLE * 2 + ["HashTag", "CashTag", "Pre", "TextLink", "TextMention", "CustomEmoji", "DateTime"])
    e = {"type": k}
    if k in ("HashTag", "CashTag"): e["tag"] = R.choice(["#", "$", ""]) + text(3); return e
    e["body"] = [text(4) if depth > 3 or R.random() < .6 else element(depth + 1) for _ in range(R.randrange(0, 4))]
    if k == "Pre" and R.random() < .6: e["language"] = R.choice(["python", "a b", ""])
    if k == "TextLink": e["url"] = "https://e.x/(a)"
    if k == "TextMention": e["user"] = person()
    if k == "CustomEmoji": e["custom_emoji_id"] = "42"
    if k == "DateTime": e["unix_time"] = 42; e.update({"date_time_format": "yMd"} if R.random() < .5 else {})
    return e
def build(e):
    if isinstance(e, str): return e
    c = getattr(F, e["type"])
    if "tag" in e: return c(e["tag"])
    extra = {k: v for k, v in e.items() if k not in ("type", "body")}
    if "user" in extra: extra["user"] = T.User(**extra["user"])
    return c(*map(build, e["body"]), **extra)
def gen_tree():
    t = element(); size = len(build(t))
    cut = lambda: R.choice([None, 0, R.randint(-2, size + 3), R.randint(0, size + 1), R.randint(0, size + 1)])
    a = {"tree": t, "slices": [[cut(), cut()] for _ in range(4)], "add": [R.choice([text(3), element(3), {**t, "body": [text(2)]} if "body" in t else t]) for _ in range(R.randrange(0, 3))]}
    def run():
        x = build(t); out = [json.dumps(rendered(x))]
        for s, e in a["slices"]: out.append(shown(lambda: json.dumps(rendered(x[s:e]))))
        for o in a["add"]: x = x + build(o); out.append(json.dumps(rendered(x)))
        return out
    return a, run
def gen_entities():
    a = marked(); return a, lambda: rendered(F.Text.from_entities(a["text"], [T.MessageEntity(**e) for e in a["entities"]]))
def gen_lists():
    k = R.choice(["line", "list", "marked", "numbered", "section", "marked_section", "numbered_section", "key_value"])
    node = lambda: text(3) if R.random() < .6 else element(3)
    a = {"kind": k, "title": node(), "items": [node() for _ in range(1 if k == "key_value" else R.randrange(0, 5))], "sep": R.choice(["", " ", "\n", ", "]), "end": R.choice(["\n", "", "!"]),
         "start": R.choice([1, 0, -2, 99]), "fmt": R.choice(["{}. ", "{0}) ", "{:03d} ", "no ", "{} {}", "{", "{{{}}}"]), "marker": R.choice(["- ", "", "• "])}
    def run():
        i = [build(x) for x in a["items"]]; t = build(a["title"]); m = {"marker": a["marker"]}; n = {"start": a["start"], "fmt": a["fmt"]}
        return rendered({"line": lambda: F.as_line(*i, end=a["end"], sep=a["sep"]), "list": lambda: F.as_list(*i, sep=a["sep"]), "marked": lambda: F.as_marked_list(*i, **m),
            "numbered": lambda: F.as_numbered_list(*i, **n), "section": lambda: F.as_section(t, *i), "marked_section": lambda: F.as_marked_section(t, *i, **m),
            "numbered_section": lambda: F.as_numbered_section(t, *i, **n), "key_value": lambda: F.as_key_value(t, i[0])}[k]())
    return a, run
class Press(CallbackData, prefix="press"):
    n: int; what: str
def gen_keyboard():
    inline = R.random() < .5; w = 8 if inline else 10
    B, M, K, key = (keyboard.InlineKeyboardBuilder, T.InlineKeyboardMarkup, T.InlineKeyboardButton, "inline_keyboard") if inline else (keyboard.ReplyKeyboardBuilder, T.ReplyKeyboardMarkup, T.KeyboardButton, "keyboard")
    names = ["force_reply"] if inline else ["is_persistent", "resize_keyboard", "one_time_keyboard", "selective", "force_reply"]
    def opts(): return {**{n: R.random() < .5 for n in names if R.random() < .4}, **({"input_field_placeholder": text(3)} if not inline and R.random() < .4 else {})}
    rows = lambda big: [[{"text": f"r{i}.{j}"} for j in range(R.randrange(0, w + (3 if big else 1)))] for i in range(R.choice([0, 1, 3, 40 if big else 2]))]
    steps = []
    for _ in range(R.randrange(0, 7)):
        o = R.choice(["add", "button", "row", "adjust", "adjust", "attach", "copy"] + ["typed"] * inline); s = {"op": o}
        if o == "typed": s["n"] = R.choice([0, -5, 2**40]); s["what"] = R.choice([text(3), "a:b", "x" * 50, "x" * 51, "ж" * 30])
        if o in ("add", "row"): s["n"] = R.choice([0, 1, 2, w, w + 1, 25, 60])
        if o == "row": s["width"] = R.choice([None, None, 1, 3, w, 0, w + 1, -1])
        if o == "adjust": s["sizes"] = [R.choice([1, 2, 3, w, 1, 2, 3, 0, w + 1, -1]) for _ in range(R.randrange(0, 4))]; s["repeat"] = R.random() < .5
        if o == "attach": s["rows"] = [[b["text"] for b in r] for r in rows(R.random() < .2)]
        steps.append(s)
    a = {"inline": inline, "from": {key: rows(R.random() < .2), **opts()}, "steps": steps, "options": {key: [], **opts()}}
    row_error = lambda s: re.sub(r"Row .* is too long", "Row .. is too long", s, flags=re.S)
    def run():
        try: b = B.from_markup(M(**json.loads(json.dumps(a["from"]))))
        except ValueError as e: raise ValueError(row_error(str(e)))
        log, made = [], 0
        for s in steps:
            bs = [K(text=str(made + i)) for i in range(s["n"] if s["op"] in ("add", "row") else 0)]
            try:
                if s["op"] == "add": made += len(bs); b.add(*bs)
                elif s["op"] == "row": made += len(bs); b.row(*bs, width=s["width"])
                elif s["op"] == "button": b.button(text=f"b{made}", **({"callback_data": "c"} if inline else {}))
                elif s["op"] == "typed": b.button(text=f"b{made}", callback_data=Press(n=s["n"], what=s["what"]))
                elif s["op"] == "adjust": b.adjust(*s["sizes"], repeat=s["repeat"])
                elif s["op"] == "attach": b.attach(B(markup=[[K(text=t) for t in r] for r in s["rows"]]))
                else: b = b.copy()
                log.append("ok")
            except ValueError as e: log.append(row_error(err(e)))
        return [log, dump(b.as_markup(**{k: v for k, v in a["options"].items() if k != key})), len(list(b.buttons))]
    return a, run, row_error

BOT = Bot("42:TEST", default=DefaultBotProperties(parse_mode="HTML", protect_content=True, show_caption_above_media=False))
CONTENT = ["text", "audio", "animation", "document", "live_photo", "photo", "sticker", "video", "video_note", "voice", "contact", "venue", "location", "poll", "dice", "story", "checklist", "rich_message", "game", "new_chat_title"]
FIELDS = {f["wire"]: f for f in TY["Message"]["fields"]}
def random_message():
    m = {"message_id": R.choice([0, 1, 77]), "date": 1700000000, "chat": obj(TY["Chat"], 2, .3)}
    m["chat"]["id"] = R.choice([5, -5, -1001234567890, -10012345678901, -100100, -1]); m["chat"]["type"] = R.choice(["private", "group", "supergroup", "channel"])
    for k in R.sample(CONTENT, R.choice([1, 1, 1, 2, 3])): m[k] = G["val"](FIELDS[k]["t"], 1, R.choice([.15, .5, 1]))
    for k in ["caption", "show_caption_above_media", "has_media_spoiler", "reply_markup", "effect_id", "link_preview_options", "message_thread_id", "is_topic_message", "business_connection_id", "from", "ephemeral_message_id"]:
        if R.random() < .3: m[k] = G["val"](FIELDS[k]["t"], 2, .5)
    if "text" in m and R.random() < .7: x = marked(.8); m["text"], m["entities"] = x["text"], x["entities"]
    elif R.random() < .5: x = marked(.8); m["caption"], m["caption_entities"] = x["text"], x["entities"]
    return m
def gen_copy():
    a = {"message": random_message(), "chat_id": R.choice([7, "@c"])}
    some = {"disable_notification": lambda: R.random() < .5, "reply_to_message_id": lambda: R.choice([0, 9]), "reply_parameters": lambda: obj(TY["ReplyParameters"], 2, .3), "allow_sending_without_reply": lambda: R.random() < .5,
            "message_thread_id": lambda: 3, "business_connection_id": lambda: R.choice(["", "bc", "bc"]), "parse_mode": lambda: R.choice(["HTML", "MarkdownV2"]), "message_effect_id": lambda: R.choice(["", "fx"]),
            "link_preview_options": lambda: obj(TY["LinkPreviewOptions"], 2, .5), "direct_messages_topic_id": lambda: 4, "suggested_post_parameters": lambda: obj(TY["SuggestedPostParameters"], 2, .5),
            "reply_markup": lambda: R.choice([{"inline_keyboard": [[{"text": "x", "callback_data": "y"}]]}, {"keyboard": [[{"text": "x"}]]}])}
    for k, f in some.items():
        if R.random() < .25: a[k] = f()
    def run():
        k = dict(a); m = T.Message.model_validate(k.pop("message"))
        for n, c in (("reply_parameters", T.ReplyParameters), ("link_preview_options", T.LinkPreviewOptions), ("suggested_post_parameters", T.SuggestedPostParameters)):
            if n in k: k[n] = c.model_validate(k[n])
        if "reply_markup" in k: k["reply_markup"] = (T.InlineKeyboardMarkup if "inline_keyboard" in k["reply_markup"] else T.ReplyKeyboardMarkup).model_validate(k["reply_markup"])
        x = m.send_copy(**k); out = []
        for n, v in x.model_dump(warnings=False).items():
            v = BOT.session.prepare_value(v, bot=BOT, files={})
            if v: out.append([n, v])
        return [x.__api_method__, out]
    return a, run
def gen_message():
    a = random_message()
    def run():
        m = T.Message.model_validate(a); gone = T.InaccessibleMessage(chat=m.chat, message_id=m.message_id, date=0)
        urls = [m.get_url(), m.get_url(force_private=True), m.get_url(include_thread_id=True), m.get_url(True, True)]
        return [[shown(lambda: m.html_text), shown(lambda: m.md_text), urls], [dump(m.as_reply_parameters()), dump(gone.as_reply_parameters())], dump(m.as_ephemeral_message_parameters(callback_query_id="q")), [m.chat.full_name, m.chat.shifted_id]]
    return a, run
def gen_user():
    a = [person(), R.choice([None, text(4)])]
    def run():
        u = T.User(**a[0]); c = T.Contact(phone_number="1", first_name=u.first_name, last_name=u.last_name)
        return [u.full_name, u.url, [u.mention_html(), u.mention_markdown()], [u.mention_html(a[1]), u.mention_markdown(a[1]), c.full_name]]
    return a, run

def sign_init(token, fields):
    s = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    return hmac.new(hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest(), s.encode(), hashlib.sha256).hexdigest()
def init_fields():
    u = {"id": R.choice([42, "42", 42.0, True, None, 4.5, "4_2"]) if R.random() < .3 else 42, "first_name": text(3) or "x"}
    for k, v in (("is_premium", [True, "true", 1, 0, "No", "x", 2, None]), ("last_name", ["Ы", 5, None]), ("zzz", [1, [1], {"a": None}]), ("allows_write_to_pm", [True, "on"])):
        if R.random() < .3: u[k] = R.choice(v)
    f = {"auth_date": R.choice(["1650385342", "0", "-5", "1650385342.5", "-1.5", "20000000001", "-20000000001", "x", "", "2022-04-19T12:00:00Z", "2022-04-19T12:00:00.5+03:00", "+7", "99999999999999999", "2022-04-19T12:00", "2022-04-19", "2022-04-19 12:00:01.25", "2022-04-31", ".5"]) if R.random() < .4 else "1650385342"}
    if R.random() < .8: f["user"] = json.dumps(u, ensure_ascii=R.random() < .5)
    for k, v in (("query_id", ["AAx", "[1]", "{"]), ("chat_type", ["sender"]), ("start_param", ["a+b c", "😀"]), ("can_send_after", ["5", "5.0", " 6 ", "1_0", "x", "5.5", "-3", "+4", "1."]), ("signature", ["zz"]), ("receiver", ['{"id":1,"first_name":"r"}', "[1]"]),
                 ("chat", ['{"id":-1,"type":"group","title":"t","username":"u"}', '{"id":-1}']), ("foo", ["bar", "[1,2]", '{"a":"b"}', "[bad]"])):
        if R.random() < .25: f[k] = R.choice(v)
    return f
def quoted(f): return "&".join(f"{urllib.parse.quote(k)}={R.choice([urllib.parse.quote, urllib.parse.quote_plus])(v)}" for k, v in R.sample(list(f.items()), len(f)))
def gen_webapp():
    token = R.choice(["42:TEST", "1:é"]); f = init_fields(); h = sign_init(token, {k: v for k, v in f.items() if v})
    how = R.randrange(8)
    if how == 1: h = h[:-1] + ("0" if h[-1] != "0" else "1")
    if how == 2: h = h.upper()
    if how == 3: h = "é" * 64
    if how == 4: f["query_id"] = "changed"
    s = quoted({**f, "hash": h})
    if how == 5: s += R.choice(["&x", "&hash=1", "&", "&a=1", "&=1", "&b=%zz%C3"])
    if how == 6: s = R.choice(["", "test&foo=bar=baz", "hash=", "a=1"])
    return [token, s], lambda: web_app.check_webapp_signature(token, s)
def person_out(u): return None if u is None else [[u.id, u.is_bot], [u.first_name, u.last_name, u.username, u.language_code], [u.is_premium, u.added_to_attachment_menu, u.allows_write_to_pm], [u.photo_url, u.model_extra or {}]]
def gen_initdata():
    s = quoted({**init_fields(), **({"hash": "abc"} if R.random() < .95 else {})})
    def run():
        try: d = web_app.parse_webapp_init_data(s)
        except ValidationError as e: raise Invalid(str(e))
        except ValueError as e: raise OnlyClass(e)
        c = d.chat
        return [d.query_id, person_out(d.user), person_out(d.receiver), None if c is None else [[c.id, c.type], c.title, [c.username, c.photo_url], c.model_extra or {}], d.chat_type, d.chat_instance, d.start_param,
                d.can_send_after, int((d.auth_date if d.auth_date.tzinfo else d.auth_date.replace(tzinfo=datetime.timezone.utc)).timestamp() // 1), d.hash, d.model_extra or {}]
    return s, run
def gen_signature():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from aiogram.utils.web_app_signature import check_webapp_signature
    key = Ed25519PrivateKey.from_private_bytes(R.randbytes(32)); pub = key.public_key().public_bytes_raw(); f = {k: v for k, v in init_fields().items() if v and k != "signature"}
    sig = key.sign(("42:WebAppData\n" + "\n".join(f"{k}={v}" for k, v in sorted(f.items()))).encode()); b = base64.urlsafe_b64encode(sig).decode().rstrip("=")
    how = R.randrange(12); bot = 42
    if how == 1: b = b[:-3] + "AAA"
    if how == 2: bot = 43
    if how == 3: b = b[:R.randrange(0, 86)]
    if how == 4: pub = pub[:-1]
    if how == 5: b = b[:10] + "!" + b[10:]
    if how == 6: b = "é" + b
    if how == 7: b += "=" * R.randrange(1, 4) + "AA"
    if how == 8: b = b.replace("-", "+").replace("_", "/")
    if how == 9: pub = Ed25519PrivateKey.from_private_bytes(R.randbytes(32)).public_key().public_bytes_raw()
    s = quoted({**f, "signature": b, **({"hash": "x"} if R.random() < .5 else {})})
    return [bot, s, list(pub)], lambda: check_webapp_signature(bot, s, pub)
def gen_widget():
    token = "123:ABC"; d = {"id": R.choice([42, "42"]), "auth_date": 1565810688}
    for k, v in (("first_name", [text(4)]), ("username", ["u"]), ("ok", [True, False, None]), ("n", [1.5, -3]), ("l", [[1, "a'b"], {"k": "v"}])):
        if R.random() < .5: d[k] = R.choice(v)
    s = "\n".join(f"{k}={d[k]}" for k in sorted(d)); h = hmac.new(hashlib.sha256(token.encode()).digest(), s.encode(), hashlib.sha256).hexdigest()
    how = R.randrange(5)
    if how == 1: d["id"] = 43
    if how == 2: h = R.choice(["", "é" * 64, h[:-1], h.upper()])
    return [token, {**d, "hash": h}], lambda: auth_widget.check_integrity(token, d | {"hash": h})

def expression(d=0):
    if d > 4 or R.random() < .25: return R.choice(["n", "n", "0", "1", "2", "3", "10", "11", "100", "07"])
    k = R.randrange(10)
    if k == 0: return "!" * R.randrange(1, 3) + "(" + expression(d + 1) + ")"
    if k == 1: return f"({expression(d + 1)})"
    if k == 2: return f"{expression(d + 1)} ? {expression(d + 1)} : {expression(d + 1)}"
    return expression(d + 1) + R.choice([" ", ""]) + R.choice(["||", "&&", "==", "!=", "<", ">", "<=", ">=", "+", "-", "*", "/", "%", "%"]) + expression(d + 1)
def gen_plural():
    from gettext import c2py
    s = expression()
    if R.random() < .15: s = R.choice([s[:-1], s + ")", s + " n", "!" + s, s.replace("n", "m"), "", "n ? 1", "5n", "n = 1", "(" * 21 + "n" + ")" * 21, "(" * 20 + "n" + ")" * 20, "n\n", s + "&1", "n ** 2", "é"])
    ns = [0, 1, 2, 5, 11, 21, 101, -1, -7, R.randrange(1000)]
    def run():
        f = c2py(s); out = []
        for n in ns:
            try: out.append(str(int(f(n))))
            except ZeroDivisionError as e: out.append(err(e))
        return out
    return [s, ns], run
TMP = tempfile.mkdtemp(prefix="diff_text")
LANGS = ["en", "uk", "ru", "pl", "ar", "ja", "fr", "cs", "lt", "ga", "sl", "pt_BR"]
def raw_mo():
    """A catalogue written by hand: both byte orders, and headers good and bad. Left out: plural forms that
    divide by zero, which Python reports at each lookup and the port treats as a missing translation."""
    import struct
    e = R.choice("<>"); charset = R.choice(["utf-8", "UTF8", "latin-1", "ISO-8859-1", "us-ascii", "utf_8", "", "klingon"])
    head = [R.choice(["Content-Type: text/plain; charset=" + charset, "content-type : x; charset=" + charset, "Content-Type: text/plain"] if R.random() < .8 else ["X: y"]),
            R.choice(["Plural-Forms: nplurals=2; plural=(n != 1);", "Plural-Forms: nplurals=3; plural=n%3;", "Plural-Forms: nplurals=2", "Plural-Forms: nplurals=1; plural=0;", "Plural-Forms: nplurals=1; plural=x;", "Language: en"]),
            "", "continued line", "#-#-#-#-#  a.po  #-#-#-#-#", "X-Y: a: b"]
    enc = lambda s: s.encode(R.choice(["utf-8", "latin-1"]), "replace")
    entries = {b"test": enc(R.choice(["tést", "test!"])), b"apple\0apples": b"\0".join(enc(f"é{i}") if R.random() < .2 else b"f%d" % i for i in range(R.randrange(1, 4)))}
    if R.random() < .9: entries[b""] = "\n".join(R.sample(head, R.randrange(2, 7))).encode()
    if R.random() < .05: entries[b"a\0b\0c"] = b"x"
    if R.random() < .3: entries[b"menu\x04test"] = b"ctx"
    ks = sorted(entries); ids = b"".join(k + b"\0" for k in ks); n = len(ks); base = 28 + 16 * n; table = [[], []]; at = [base, base + len(ids)]
    for k in ks:
        for j, x in enumerate((k, entries[k])): table[j].append(struct.pack(e + "II", len(x), at[j])); at[j] += len(x) + 1
    return struct.pack(e + "7I", 0x950412de, R.choice([0, 0, 0, 1, 0x10000, 0x20000]), n, 28, 28 + 8 * n, 0, 0) + b"".join(table[0] + table[1]) + ids + b"".join(entries[k] + b"\0" for k in ks) + b"\0" * R.randrange(0, 3)
def gen_mo():
    """One directory of catalogues per case, asked through I18n and GNUTranslations."""
    from babel.messages.catalog import Catalog
    from babel.messages.mofile import write_mo
    from aiogram.utils.i18n import I18n
    root = tempfile.mkdtemp(dir=TMP); ids = ["test", "apple", "é ключ", "a\nb", "{} 😀"]
    for l in R.sample(LANGS, 3):
        c = Catalog(locale=l, charset=R.choice(["utf-8", "utf-8", "UTF-8"]))
        for i in ids:
            if R.random() < .7: c.add((i, i + "s"), tuple(f"{l}:{i}:{n}" for n in range(c.num_plurals))) if R.random() < .6 else c.add(i, f"{l}:{i}")
            if R.random() < .4: c.add((i, i + "s"), tuple(f"{l}:ctx:{n}" for n in range(c.num_plurals)), context="menu") if R.random() < .5 else c.add(i, f"{l}:ctx", context="menu")
        os.makedirs(f"{root}/{l}/LC_MESSAGES")
        with open(f"{root}/{l}/LC_MESSAGES/messages.mo", "wb") as f: write_mo(f, c)
    spoiled = R.random() < .4
    if spoiled:
        p = f"{root}/{l}/LC_MESSAGES/messages.mo"
        with open(p, "wb") as f: f.write(raw_mo())
    open(f"{root}/messages.pot", "w").close()
    if R.random() < .2: os.makedirs(f"{root}/empty")
    # One broken locale at most: with two, the order of the directory decides which is reported.
    source_only = not spoiled and R.random() < .1
    if source_only: os.makedirs(f"{root}/xx/LC_MESSAGES"); open(f"{root}/xx/LC_MESSAGES/messages.po", "w").close()
    if not source_only and R.random() < .1:
        p = f"{root}/{l}/LC_MESSAGES/messages.mo"; b = bytearray(open(p, "rb").read())
        b[R.choice([0, 6, 8, 16, 30])] ^= 0xff; open(p, "wb").write(b[:R.choice([len(b), len(b) // 2, 10])])
    a = {"path": root, "ask": [[R.choice(ids + ["nope"]), R.choice([None, "many", ""]), R.choice([0, 1, 2, 5, 11, 21, 100, -1]), R.choice([None, "xx", *LANGS])] for _ in range(40)],
         "context": [[["menu", R.choice(ids)], ["many", R.choice([0, 1, 2, 5, 21]), R.choice(LANGS)]] for _ in range(20)]}
    def run():
        try: i = I18n(path=root)
        except Exception as e:
            if isinstance(e, UnicodeDecodeError): e = OnlyClass(e)  # without the byte
            raise e
        out = [i.gettext(s, p, n, l) for s, p, n, l in a["ask"]]
        for (c, s), (p, n, l) in a["context"]:
            if l in i.locales: t = i.locales[l]; out += [t.pgettext(c, s), t.npgettext(c, s, p, n)]
        return [sorted(i.available_locales), out]
    return a, run
IDS = localedata.locale_identifiers()
def gen_locale():
    from babel.core import get_global
    sep = R.choice("--_"); k = R.randrange(6)
    if k < 2: s = R.choice(IDS).replace("_", sep)
    elif k == 2: s = R.choice(list(get_global("likely_subtags"))).replace("_", sep)
    elif k == 3: s = sep.join([R.choice(list(get_global("language_aliases")) + ["en", "zh", "sr", "und"]), R.choice(list(get_global("territory_aliases")) + ["ZZ", "TW", "US"])])
    elif k == 4: s = sep.join(R.choice(["zh", "en", "Hant", "TW", "us", "419", "Zzzz", "xx", "unknown", "POSIX", "1abc", "valencia", "ca", "es", "q", ""]) for _ in range(R.randrange(1, 5)))
    else: s = R.choice(["", "C", "posix", "C.UTF-8", "en_US.UTF-8", "de@euro", "de@", "pt-br", "zh-hans", "zh-hant", "zh-TW", "uk-UA", "e1", "root", "en US", "iw", "no", "sh", "é"])
    s = R.choice([str, str.lower, str.upper])(s)
    def run():
        try: l = Locale.parse(s, sep=sep)
        except UnknownLocaleError: return "unknown"
        return f"{l} {l.language} {l.territory or '-'}"
    return [s, sep], run
RIGHTS = ["change_info", "post_messages", "edit_messages", "delete_messages", "restrict_members", "invite_users", "pin_messages", "promote_members", "manage_video_chats", "anonymous", "manage_chat", "manage_topics", "post_stories", "edit_stories", "delete_stories", "manage_direct_messages", "manage_tags"]
def gen_link():
    part = lambda: R.choice(["a", "b.html", "..", ".", "", "c d", "é", "x;y", "q?z=1", "#f", "http:", "https:", "tg:", "//h", "a:b", "\tt", " s", "😀", "a=b", "&", "%41", "+", "%zz", "x=%F0%9F", "k=v"])
    a = {"base": R.choice(["https://t.me", "https://docs.aiogram.dev//en/dev-3.x/", "https://a.b/c/d;p?q=1#f", "https://a.b/c/../d/"]), "url": R.choice(["/", "&", ""]).join(part() for _ in range(R.randrange(0, 5))),
         "path": [part() for _ in range(R.randrange(0, 4))], "query": [[R.choice("abc") + str(i), text(3)] for i in range(R.randrange(0, 3))], "fragment": R.choice(["", "", "x y"]), "strict": R.random() < .5,
         "rights": [R.random() < .2 for _ in RIGHTS], "parameter": R.choice([None, None, "a b"])}
    def qsl():
        try: return [list(p) for p in urllib.parse.parse_qsl(a["url"], strict_parsing=a["strict"])]
        except ValueError: return None
    def run():
        o = {"fragment_": a["fragment"] or None, **dict(a["query"])}
        return [[urllib.parse.urljoin(a["base"], a["url"]), qsl()], [L.docs_url(*a["path"], **o), L.create_telegram_link(*a["path"], **o), L.create_tg_link("x", **o)],
                L.create_channel_bot_link("bot", a["parameter"], **dict(zip(RIGHTS, a["rights"])))]
    return a, run
def gen_markdown():
    c = [text(4) for _ in range(R.randrange(2, 4))]; s = R.choice([" ", "", ", ", "\n", "*"]); k = {"sep": s}
    return [c, s], lambda: [MD.text(*c, **k), MD.bold(*c, **k), MD.hbold(*c, **k), MD.italic(*c, **k), MD.hitalic(*c, **k), MD.code(*c, **k), MD.hcode(*c, **k), MD.pre(*c), MD.hpre(*c), MD.underline(*c, **k), MD.hunderline(*c, **k),
        MD.strikethrough(*c, **k), MD.hstrikethrough(*c, **k), MD.link(c[0], c[1]), MD.hlink(c[0], c[1]), MD.blockquote(*c), MD.hblockquote(*c, **k), MD.hide_link(c[0])]
def gen_format():
    spec = R.choice(["", "*", "é", "0", "<"]) + R.choice(["", "<", ">", "^", "="]) + R.choice(["", "+", "-", " "]) + R.choice(["", "#"]) + R.choice(["", "0"]) + R.choice(["", "5", "12"]) + R.choice(["", "", ",", "_"]) + R.choice(["", "", "", ".2", ".0", ".15"]) + R.choice(["", "d", "x", "X", "b", "o", "c", "e", "E", "f", "F", "g", "G", "%", "n", "s", "q"])
    f = R.choice(["{}. ", "{0}", "{{{}}}", "{1}", "{x}", "{", "}", "{} {}", "{0} {0}", "{} {0}", "{0} {}", "{0", "é{}", "", "{!r}", "{!s:>5}", "{!a:x}", "{!z}", "{!é}", "{!}", "{!}}", "{!rr}", "{!", "{:", "{:{", "{:}}", "{0[}", "{0[:]}", "{0[!r]!r}", "{!r", "{a{", "{0.real}", "{.imag}", "{0.nope}", "{0[1]}", "{:{}}", "{0:{0}}", "{0:>{0}}", "{:{:{}}}", "{!r:*^9}", "{0.numerator:03}"] + ["{:" + spec + "}"] * 20)
    n = R.choice([0, 1, 7, -7, 65, 999, 1000, -1234567, 2**40, -2**63, 0x1F600, 0xD800])
    if "{0}" in f[1:] and n > 10**6: n = 7  # a width of 2**40: MemoryError in Python, a ValueError here
    def run():
        try:
            r = f.format(n)
            if "\ud800" in r: raise OverflowError  # no such text in Blood
            return r
        except (ValueError, OverflowError) as e:
            if isinstance(e, OverflowError): raise OnlyClass(e)
            raise
    return [f, n], run
def gen_repr():
    s = "".join(chr(R.choice([R.randrange(0x300), R.randrange(0xD800), R.randrange(0xE000, 0x110000)])) for _ in range(4)) + R.choice(["", "'", '"', "'\""]) + text(3)
    return s, lambda: repr(s)
def gen_album():
    kinds = {"audio": T.InputMediaAudio, "document": T.InputMediaDocument, "photo": T.InputMediaPhoto, "video": T.InputMediaVideo}
    ms = []
    for _ in range(R.choice([0, 1, 2, 3, 10, 11])): o = obj(TY[R.choice(list(kinds.values())).__name__], 1, .4); ms.append(o)
    a = {"media": ms, **({"caption": text(4)} if R.random() < .7 else {}), **({"caption_entities": marked(1)["entities"]} if R.random() < .5 else {})}
    es = [T.MessageEntity(**e) for e in a["caption_entities"]] if "caption_entities" in a else None
    return a, lambda: [dump(m) for m in media_group.MediaGroupBuilder([kinds[o["type"]].model_validate(o) for o in ms], a.get("caption"), es).build()]
def gen_dump():
    o = obj(TYM["SendMessage"], 0, R.choice([.2, 1])); name = R.random() < .5
    return [o, name], lambda: serialization.deserialize_telegram_object_to_python(SendMessage.model_validate(o), DefaultBotProperties(parse_mode="HTML", link_preview_is_disabled=True), name)
def gen_redact():
    s = "".join(R.choice(["/bot", "bot", "/", "42", ":", "A" * 30, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_", "short", " ", "'", '"', "?", "#", "ж", "😀", "é", "٣", "_", "-", "\n", "\u00a0", "12345:"]) for _ in range(R.randrange(1, 9)))
    return s, lambda: _redact(s)
def gen_place():
    a, b, c = ("".join(R.choice(["a", "/", "//", ".", "..", "/a/b", "a b", "ж", "'", "", "/srv", "./"]) for _ in range(R.randrange(1, 5))) for _ in range(3))
    if R.random() < .6: c = a + R.choice(["/", ""]) + c
    return [a, b, c], lambda: str(SimpleFilesPathWrapper(pathlib.Path(a), pathlib.Path(b)).to_local(c))
def gen_address():
    u = "http://" + R.choice(["h", "h:81", "пример.рф"]) + "/" + "".join(R.choice(["a", "/", "%20", "%zz", "%", "ж", "😀", " ", "+", "&", "=", "[", "]", "{", "|", "^", "`", "\\", "<", '"', "'", "?", "x=1", "~", "!", "(", ",", "$", "@", ":", "%D0", "\x01", "\t"]) for _ in range(R.randrange(8)))
    return u, lambda: str(URL(u)), lambda v: str(URL(v))  # yarl also rewrites the escapes that are there already
TYM = {m["name"]: m for m in G["D"]["methods"]}

def num(v):  # 1.0 and 1 are the same JSON number; objects aren't ordered
    if isinstance(v, dict): return {k: num(x) for k, x in v.items() if x is not None}
    if isinstance(v, (list, tuple)): return [num(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) and abs(v) < 2**53 else v
def js(s):
    """Values the host nests as JSON text compare as values."""
    if isinstance(s, str) and (s[:1] in ("[", "{") or s in ("true", "false", "null") or re.fullmatch(r"-?[0-9.]+(e-?[0-9]+)?", s)):
        try: return js(json.loads(s))
        except ValueError: return s
    if isinstance(s, (list, tuple)): return [js(x) for x in s]
    return num(s) if not isinstance(s, str) else s
def main():
    ops = {k[4:]: v for k, v in globals().items() if k.startswith("gen_")}
    if "signature" in ops and not os.environ.get("PYLIB"): del ops["signature"]; print("signature skipped: PYLIB isn't set")
    jobs = []
    for op, gen in ops.items():
        if ONLY and op not in ONLY: continue
        for _ in range(N):
            a, run, *fix = gen(); arg = json.loads(json.dumps(a))
            try: w = json.loads(json.dumps(run()))
            except Exception as e: w = err(e)
            jobs.append((op, arg, w, fix))
    exe = os.environ.get("DIFF_TEXT", os.path.join(H, "..", "target", "diff_text"))
    p = subprocess.run([exe], input="".join(json.dumps({"op": o, "arg": a}) + "\n" for o, a, _, _ in jobs), capture_output=True, text=True)
    if p.returncode: print("exit", p.returncode, p.stderr[-1500:])
    got = p.stdout.split("\n")[:-1]; bad, stat = {}, {}
    if os.environ.get("BREAK"):
        seen = set()
        for i, (o, _, w, _) in enumerate(jobs):
            # The first answer worth it: one letter or digit in its middle becomes another one. Answers of
            # which only the failure is compared aren't.
            v = json.loads(got[i]) if i < len(got) else ""
            spots = [n for n, c in enumerate(v) if c.isascii() and c.isalnum() and v[n - 1:n] != "\\"]
            if o in seen or not spots or (isinstance(w, str) and w.startswith("!?")): continue
            # A null field is the same as none, so its name isn't a wrong answer: look for a letter that matters.
            for n in spots[len(spots) // 2:] + spots[:len(spots) // 2]:
                x = {"true": "false", "false": "true"}.get(v) or v[:n] + (str((int(v[n]) + 1) % 10) if v[n].isdigit() else "q" if v[n] != "q" else "z") + v[n + 1:]
                if js(x) != js(v): seen.add(o); got[i] = json.dumps(x); break
    for (op, arg, w, fix), g in zip(jobs, got + [None] * (len(jobs) - len(got))):
        s = stat.setdefault(op, [0, 0, 0]); s[0] += 1
        v = None if g is None else json.loads(g)
        for f in fix:
            try: l = json.loads(v or ""); l[0] = [f(x) for x in l[0]]; v = json.dumps(l)
            except ValueError: v = v and f(v)
        if isinstance(w, str) and w.startswith("!?"): ok = v is not None and (v.startswith("!" + w[2:] + ":") or w == "!?ValidationError" and v.startswith("?bad"))
        elif isinstance(w, str): ok = v == w
        else: ok = v is not None and js(v) == js(w) and v[:1] in "[{tf"
        if isinstance(w, str) and w.startswith("!"): s[2] += 1
        if not ok: s[1] += 1; bad.setdefault(op, []).append((arg, w, v))
    for op, (n, b, e) in stat.items(): print(f"{op:10} {n:6} cases, {n - b:6} equal, {b:4} differ; {e} are errors in Python")
    kinds = {w[0] for o, _, w, _ in jobs if o == "copy" and isinstance(w, list)}
    if kinds: print(f"copy made {len(kinds)} of 18 request types")
    print(f"{len(jobs)} cases, {len(got)} answers, {sum(map(len, bad.values()))} differ")
    show = int(os.environ.get("SHOW", 2)); cut = int(os.environ.get("CUT", 700))
    for op, l in bad.items():
        for a, w, v in sorted(l, key=lambda x: len(json.dumps(x[0])))[:show]:
            print("--", op); print("  in  ", json.dumps(a, ensure_ascii=False)[:cut]); print("  want", (json.dumps(w, ensure_ascii=False))[:cut]); print("  got ", str(v)[:cut])
    return bool(bad) or len(got) != len(jobs)
if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    import shutil
    try: code = main()
    finally: shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(code)
