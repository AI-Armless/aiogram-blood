"""End to end: the original Python examples and their ports against one local Bot API server.

Both bots get the same conversation, by polling or by HTTP, and must behave the same: every request to the Bot API with
its fields and files, every response to Telegram or to a browser, which updates count as handled, and how the process
ends. The next update is given only after the bot is done with the one before it, as a person would do.

usage: tools/e2e_bots.py DIR_WITH_PYTHON_EXAMPLES [example ..]
Build the ports first: for n in echo form ..; do blood build --dev bots.$n.main -o target/bot_$n; done
TARGET=DIR takes the ports from elsewhere. SHOW=1 prints what Python did.
BREAK=1 spoils every recorded value of the port in turn and expects each of them to be noticed.

Three originals don't do what they say, see `REPAIRS`: the ports do, and are compared with the repaired originals.

A comparison counts only if Python did at least as much as the conversation says (`least`), finished every update, and
ran every line of its example except those listed in `never`. Examples with a server need the ports 8080 and 8081.
"""
import asyncio, copy, hashlib, hmac, json, os, re, shutil, signal, ssl, subprocess, sys, tempfile, threading, time, urllib.parse
from dataclasses import dataclass, field

H = os.path.dirname(os.path.abspath(__file__))
TOKEN = "42:TEST"

REPAIRS = [
    # `Bot(parse_mode=..)` is a TypeError since aiogram 3.7: the example doesn't start.
    ("multibot.py", '"parse_mode": ParseMode.HTML}', '"default": __import__("aiogram").client.default.DefaultBotProperties(parse_mode=ParseMode.HTML)}'),
    # Scenes try their own handlers before those of their base, so "Cancel" and "Back" are taken for a name or a language.
    ("scene.py", "class CancellableScene(Scene):", "class CancellableScene(Scene, attrs_resolver=__import__('aiogram').utils.class_attrs_resolver.get_reversed_mro_unique_attrs_resolver):"),
    # A message has no field `message`, so the filter passes for messages via bots, too.
    ("web_app/handlers.py", "~F.message.via_bot", "~F.via_bot"),
]
def repaired(examples, to):
    shutil.copytree(examples, to, ignore=shutil.ignore_patterns("__pycache__"))
    for name, old, new in REPAIRS:
        text = open(f"{to}/{name}").read(); assert text.count(old) == 1, f"{name} isn't what it was: no {old}"
        open(f"{to}/{name}", "w").write(text.replace(old, new))
    return to


# The Bot API server

API = {m["api"]: m for m in json.load(open(os.path.join(H, "api.json")))["methods"]}
TYPES = {t["name"]: t for t in json.load(open(os.path.join(H, "api.json")))["types"]}
ME = {**{f["wire"]: False for f in TYPES["BotFullInfo"]["fields"] if f["d"] is None and f["t"]["k"] == "bool"}, "is_bot": True, "first_name": "T"}
NAMES = {"42": "testbot", "77": "otherbot", "88": "thirdbot"}


class Server:
    """Answers any request and remembers it. `updates` are for `getUpdates`, `refuse` is what it refuses."""
    def __init__(s, updates, refuse):
        s.updates, s.refuse, s.log, s.last, s.given, s.done, s.bot = updates, refuse, [], time.monotonic(), None, asyncio.Event(), None
    async def quiet(s, update_id=None):
        """Waits until the bot has handled the update and makes no more requests."""
        end = time.monotonic() + 15
        while update_id is not None and not s.bot.finished(update_id):
            if time.monotonic() > end or s.bot.p.poll() is not None: s.log.append(["nothing came of update", update_id]); return
            await asyncio.sleep(.01)
        s.last = max(s.last, time.monotonic() - .05)
        while time.monotonic() - s.last < .25: await asyncio.sleep(.01)
    async def api(s, req):
        from aiohttp import web
        token, method = req.match_info["token"], req.match_info["method"]; form = await req.post()
        if method == "getUpdates":
            if s.given is None: s.log.append([token, method, readable({k: v for k, v in form.items() if k != "offset"})])
            new = [u for u in s.updates if u["update_id"] >= int(form.get("offset", 0))]
            await s.quiet(s.given)
            if not new: s.done.set(); await asyncio.sleep(1); return web.json_response({"ok": True, "result": []})
            s.given = new[0]["update_id"]; return web.json_response({"ok": True, "result": new[:1]})
        s.last = time.monotonic(); s.log.append([token, method, readable(form)])
        if refused := s.refuse(token, method, form):
            return web.json_response({"ok": False, "error_code": refused[0], "description": refused[1]}, status=refused[0])
        kind = API[method]["returns"]; bot_id = token.split(":")[0]
        result = {"message_id": 100 + len(s.log), "date": 1, "chat": CHAT, "text": "t"}
        if method == "getMe": result = {**ME, "id": int(bot_id), "username": NAMES.get(bot_id, "bot")}
        elif kind["k"] == "bool": result = True
        elif kind.get("n") == "SentWebAppMessage": result = {"inline_message_id": "i"}
        return web.json_response({"ok": True, "result": result})


def readable(form):
    """Fields of a request. Python gives files random names, so they are named in order, and followed by what is in them."""
    out, files = {}, [k for k, v in form.items() if hasattr(v, "file")]
    for k, v in form.items():
        if k in files: out[f"file {files.index(k)}"] = [v.filename, hashlib.sha256(v.file.read()).hexdigest()]; continue
        for i, name in enumerate(files): v = v.replace(f"attach://{name}", f"attach://file {i}")
        try: out[k] = json.loads(v) if v[:1] in ("[", "{") else v
        except ValueError: out[k] = v
    return out


class Process:
    """A bot and what it writes."""
    def __init__(s, command, env):
        s.p = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace"); s.lines = []
        s.reader = threading.Thread(target=lambda: s.lines.extend(iter(lambda: s.p.stdout.readline() or None, None)), daemon=True); s.reader.start()
    def find(s, pattern): return [m.groups() for line in list(s.lines) for m in re.finditer(pattern, line)]
    def finished(s, update_id): return any(int(i) == update_id for i, *_ in s.find(HANDLED))
    async def stop(s, sig=signal.SIGINT):
        if sig: s.p.send_signal(sig)
        try: code = await asyncio.to_thread(s.p.wait, 15)
        except subprocess.TimeoutExpired: s.p.kill(); code = "didn't stop"
        await asyncio.to_thread(s.reader.join, 5); return code
HANDLED = r"Update id=(\d+) is (handled|not handled|skipped).*? by bot id=(\d+)"


# Conversations

USER = {"id": 5, "is_bot": False, "first_name": "Ann <3", "last_name": "Lee"}
BOT = {"id": 42, "is_bot": True, "first_name": "T", "username": "testbot"}
CHAT = {"id": 5, "type": "private", "first_name": "Ann <3"}
GROUP = {"id": -100500, "type": "supergroup", "title": "G"}


def message(**fields): return {"message": {"message_id": 7, "date": 1700000000, "chat": CHAT, "from": USER, **fields}}
def text(t, **fields): return message(text=t, **({"entities": [{"type": "bot_command", "offset": 0, "length": len(t.split()[0])}]} if t.startswith("/") else {}), **fields)
def member(status):
    kind = {"creator": "Owner", "kicked": "Banned"}.get(status, status.capitalize())
    needed = {f["wire"]: {"bool": False, "int": 0, "datetime": 0}.get(f["t"]["k"], 0) for f in TYPES[f"ChatMember{kind}"]["fields"] if f["d"] is None}
    return {**needed, "status": status, "user": BOT}
def member_changed(kind, old, new): return {kind: {"chat": GROUP, "from": USER, "date": 1700000000, "old_chat_member": member(old), "new_chat_member": member(new)}}
def button(data, **fields): return {"callback_query": {"id": "q1", "from": USER, "chat_instance": "c", "data": data, "message": {"message_id": 8, "date": 1700000000, "chat": CHAT, "from": BOT, "text": "b"}, **fields}}
def checkout(payload): return {"pre_checkout_query": {"id": "p1", "from": USER, "currency": "XTR", "total_amount": 42, "invoice_payload": payload}}

PHOTO = message(photo=[{"file_id": "s", "file_unique_id": "1", "width": 1, "height": 1}, {"file_id": "big", "file_unique_id": "2", "width": 9, "height": 9}], caption="a *b*", caption_entities=[{"type": "bold", "offset": 2, "length": 3}])
DICE = message(dice={"emoji": "🎲", "value": 3})
NEW_TITLE = message(new_chat_title="x")  # can't be copied
ECHO = [text("/start"), text("hi <b> & 😀"), PHOTO, NEW_TITLE, DICE,
    message(sticker={"file_id": "st", "file_unique_id": "q", "type": "regular", "width": 1, "height": 1, "is_animated": False, "is_video": False}),
    message(poll={"id": "p", "question": "q?", "options": [{"persistent_id": "a", "text": "a", "voter_count": 0}, {"persistent_id": "b", "text": "b", "voter_count": 1}], "total_voter_count": 1, "is_closed": False, "is_anonymous": True, "type": "regular", "allows_multiple_answers": False, "allows_revoting": False, "members_only": False})]


@dataclass
class Post:
    """An update brought by Telegram."""
    update: dict
    path: str = "/webhook"
    secret: str | None = None
@dataclass
class Ask:
    """Any other request to the server of the bot. `whole` compares the response and not only its status."""
    method: str
    path: str
    body: bytes | dict = b""
    headers: dict = field(default_factory=dict)
    whole: bool = True
    plain: bool = False
@dataclass
class Talk:
    python: str
    steps: list                      # updates for polling, `Post` and `Ask` for a server, or command lines
    least: int                       # what Python has to do at least: requests it makes and responses it gives
    port: int = 0                    # of the bot's own server
    tls: bool = False
    env: dict = field(default_factory=dict)
    refuse: object = lambda token, method, form: None
    says: str = r"$^"                # lines of the output that must be equal, too
    never: tuple = ()                # lines of the original that can't run


def quiz(*answers): return [text("/quiz"), *map(text, answers)]
def signed(token=TOKEN, **fields):
    """Init data of a Web App, as Telegram signs it."""
    fields = {"query_id": "AAQ", "user": json.dumps({"id": 5, "first_name": "Ann <3"}), "auth_date": "1700000000", **fields}
    fields = {k: v for k, v in fields.items() if v is not None}
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urllib.parse.urlencode({**fields, "hash": hmac.new(secret, "\n".join(f"{k}={v}" for k, v in sorted(fields.items())).encode(), hashlib.sha256).hexdigest()})
def refused_webhook(path, **more): return [
    Ask("POST", path, b'{"update_id": 900}', {"X-Telegram-Bot-Api-Secret-Token": "wrong"}, **more), Ask("POST", path, b'{"update_id": 901}', **more),
    Ask("POST", path, b"not json", {"X-Telegram-Bot-Api-Secret-Token": "my-secret"}, whole=False, **more), Ask("GET", path, whole=False, **more), Ask("POST", "/elsewhere", whole=False, **more)]
WEBHOOK = [*[Post(u, secret="my-secret") for u in (*ECHO, text("/start@testbot"), text("/start@other"))], Post({"message": {"bad": 1}}, secret="my-secret")]
MAIN, OTHER, THIRD = "/webhook/main", "/webhook/bot/77:OTHER", "/webhook/bot/88:THIRD"
FORM = [*map(text, ("hello", "/cancel", "/start", "Ann <i>", "maybe", "YES", "Python", "/start", "Bob", "no", "/start", "/start@testbot", "CANCEL", "cancel", "/start", "Eve", "yes", "C++ & <b>", "/start@other", "x"))]

TALKS = {
    "echo": Talk("echo_bot.py", ECHO, 9),
    "form": Talk("finite_state_machine.py", FORM, 19),
    "error_handling": Talk("error_handling.py", [*map(text, ("/age", "/age old", "/age 42", "/age 007", "/age -1", "/name", "/name Ann &amp; Bob", "/name refused", "hello"))], 9,
        refuse=lambda t, m, form: (400, "Bad Request: can't parse entities") if "refused" in form.get("text", "") else None,
        says=r"(Error (?:`Invalid` )?caught: \w+\(.*\)) while processing"),
    "context_addition_from_filter": Talk("context_addition_from_filter.py", [text("hello"), text("HeLLo"), text("hello there"), text("bye")], 4),
    "own_filter": Talk("own_filter.py", [text("hello"), text("Hello"), PHOTO, text("hello")], 2),
    "specify_updates": Talk("specify_updates.py", [text("/start"), text("hi"), button("*"), member_changed("chat_member", "member", "administrator"), member_changed("chat_member", "left", "restricted"),
        {"edited_message": text("x")["message"]}, member_changed("my_chat_member", "member", "kicked"), member_changed("my_chat_member", "administrator", "left"),
        member_changed("my_chat_member", "left", "member"), member_changed("my_chat_member", "member", "administrator"), {"channel_post": {"message_id": 7, "date": 1, "chat": {"id": -1, "type": "channel", "title": "c"}, "text": "/start"}}], 10),
    "stars_invoice": Talk("stars_invoice.py", [text("/start"), checkout("demo"), checkout("another"), message(successful_payment={"currency": "XTR", "total_amount": 42, "invoice_payload": "demo", "telegram_payment_charge_id": "ch<1>", "provider_payment_charge_id": "pr"}), text("hi")], 6,
        never=('await query.answer(ok=False, error_message="The product is out of stock")',)),  # the filter lets only "demo" in
    "multi_file_bot": Talk("multi_file_bot/bot.py", ECHO, 9),
    "multibot": Talk("multibot.py", [*[Post(text(t), MAIN) for t in ("/add", "/add nonsense", "/add 66:BAD", "/start", "hello", "/add 77:OTHER")],
        *[Post(u, OTHER) for u in FORM[:7]], Post(text("/start"), OTHER), Post(text("Third"), THIRD), Post(text("/start"), THIRD), Post(text("Third"), THIRD), Post(text("Second"), OTHER), Post(text("/add 66:BAD"), OTHER), Post(text("Ann"), MAIN),
        Ask("POST", "/webhook/bot/nonsense", b'{"update_id": 900}', whole=False), *refused_webhook(MAIN)[2:]], 42, port=8080,
        refuse=lambda token, m, f: (401, "Unauthorized") if token == "66:BAD" else None),
    "scene": Talk("scene.py", [*map(text, ("hi", "/demo")), button("start"), text("🔙 back"), text("DEMO"), text("🔙 Back"), text("demo"), text("Ann <i>"), text("hmm"), text("/demo"), text("🔙 Back"), text("Ann"), text("yes"), text("🔙 Back"), text("YES"), text("Rust & co"),
        text("demo"), text("Bob"), text("No"), text("demo"), text("❌ cancel"), text("demo"), text("Bob"), text("yes"), text("PYTHON"), button("other"), text("demo"), button("start"), text("❌ Cancel"),
        button("start", message={"message_id": 8, "date": 0, "chat": CHAT}), text("x"), text("yes"), text("Go"), text("demo"), text("🔙 Back")], 63),
    "quiz_scene": Talk("quiz_scene.py", [text("hi"), text("/start"), *quiz("Paris", "Madrid", "Berlin", "London", "Rome"), text("hi"), *quiz("🔙 Back"), *quiz("Paris", "🔙 Back", "London", "Paris"), PHOTO, text("<b>"), text("🚫 Exit"),
        *quiz("Madrid"), text("/quiz"), text("Paris"), text("/start"), text("/start"), *quiz("🚫 Exit")], 36),
    "echo_bot_webhook": Talk("echo_bot_webhook.py", [*WEBHOOK, *refused_webhook("/webhook"), Post(text("/start"), secret="my-secret")], 28, port=8080),
    "echo_bot_webhook_ssl": Talk("echo_bot_webhook_ssl.py", [*WEBHOOK, *refused_webhook("/webhook"), Ask("GET", "/webhook", plain=True, whole=False), Post(text("/start"), secret="my-secret")], 29, port=8080, tls=True),
    "web_app": Talk("web_app/main.py", [*[Post(u) for u in (text("/start"), text("/webview"), text("hi"), PHOTO, text("x", via_bot=BOT), {"edited_message": text("x")["message"]})],
        Ask("GET", "/demo"), Ask("POST", "/demo", whole=False), Ask("GET", "/demo.html", whole=False),
        *[Ask("POST", p, {"_auth": auth, "with_webview": w}) for p in ("/demo/checkData", "/demo/sendMessage") for auth, w in ((signed(), "0"), (signed(), "1"), (signed() + "0", "1"), (signed("43:OTHER"), "1"), ("", "0"), ("hash=1", "0"))],
        Ask("POST", "/demo/sendMessage", {"_auth": signed(query_id=None), "with_webview": "0"}, whole=False), Ask("POST", "/demo/sendMessage", {"_auth": signed(query_id="old"), "with_webview": "0"}, whole=False),
        *refused_webhook("/webhook")[2:], Post(text("/start"))], 39, port=8081, env={"APP_BASE_URL": "https://app.example"},
        refuse=lambda t, m, form: (400, "Bad Request: query is too old") if form.get("web_app_query_id") == "old" else None),
    "without_dispatcher": Talk("without_dispatcher.py", [["--token", TOKEN, "--chat-id", "5"], ["--token", TOKEN, "--chat-id", "5", "-m", "hi <b>&amp;</b>"], ["--message=x y", "--chat-id=-100123", "--token=" + TOKEN], ["--help"],
        ["--token", TOKEN, "--chat-id", "abc"], ["--token", TOKEN], ["--chat-id", "5"], ["--token", "non sense", "--chat-id", "5"], ["--token", TOKEN, "--chat-id", "403"], ["--token", TOKEN, "--chat-id", "5", "--nope"]], 5,
        refuse=lambda t, m, form: {None: (400, "Bad Request: chat_id is empty"), "403": (403, "Forbidden: bot was blocked by the user")}.get(form.get("chat_id"))),
}


async def talk(t, command, base_env, port_of_server=None):
    """Has the conversation with one bot. Gives what it did, and its output."""
    from aiohttp import ClientConnectionError, ClientSession, web
    steps = [copy.deepcopy(u) for u in t.steps]; polling = not t.port and isinstance(steps[0], dict); updates = []
    for u in steps:
        u = u.update if isinstance(u, Post) else u
        if isinstance(u, dict): u["update_id"] = len(updates) + 1; updates.append(u)
    s = Server(updates, t.refuse); app = web.Application(); app.router.add_post("/bot{token}/{method}", s.api); runner = web.AppRunner(app); await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0); await site.start(); base = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
    env = {**os.environ, **base_env, **t.env, "BOT_TOKEN": TOKEN, "BOT_API": base}; command = [c.replace("SERVER", base) for c in command]
    if not polling and not t.port:  # command lines
        out = []
        for args in steps:
            s.log.append(["run", *args]); s.bot = Process([*command, *args], env); s.log.append(["failed" if await s.bot.stop(None) else "ok"]); out += s.bot.lines
        await runner.cleanup(); return {"did": s.log, "handled": [], "says": [], "exit": 0}, out
    s.bot = Process(command, env)
    if polling:
        end = time.monotonic() + 60
        while not s.done.is_set() and s.bot.p.poll() is None and time.monotonic() < end: await asyncio.sleep(.05)
        if not s.done.is_set(): s.log.append(["the conversation didn't come to its end"])
    else:
        secure = ssl.create_default_context(cafile=base_env["WEBHOOK_SSL_CERT"]) if t.tls else None
        while s.bot.p.poll() is None:  # until the server of the bot is there
            try: (await asyncio.open_connection("127.0.0.1", t.port))[1].close(); break
            except OSError: await asyncio.sleep(.1)
        await s.quiet()
        async with ClientSession() as web_client:
            for step in steps:
                at = len(s.log); update_id = None; plain = False; whole = True
                if isinstance(step, Post):
                    update_id = step.update["update_id"]; method, path, body = "POST", step.path, json.dumps(step.update).encode()
                    headers = {"Content-Type": "application/json", **({"X-Telegram-Bot-Api-Secret-Token": step.secret} if step.secret else {})}
                else: method, path, body, headers, whole, plain = step.method, step.path, step.body, step.headers, step.whole, step.plain
                try:
                    async with web_client.request(method, f"http{'s' if t.tls and not plain else ''}://127.0.0.1:{t.port}{path}", data=body, headers=headers, ssl=secure or True) as r:
                        answer = [r.status]
                        if whole:
                            raw = await r.read(); answer += [r.content_type, json.loads(raw) if r.content_type == "application/json" else raw.decode() if len(raw) < 300 else hashlib.sha256(raw).hexdigest()]
                except ClientConnectionError: answer = ["no response"]
                await s.quiet(update_id); s.log.insert(at, ["response to", method, path, answer])
    code = await s.bot.stop(); await runner.cleanup()
    return json.loads(json.dumps({"did": s.log, "handled": s.bot.find(HANDLED), "says": s.bot.find(t.says), "exit": code})), s.bot.lines


def first_difference(want, got):
    if want.keys() != got.keys(): return "a part is missing"
    for part in want:
        if isinstance(want[part], list):
            for i in range(max(len(want[part]), len(got[part]))):
                w, g = (x[part][i] if i < len(x[part]) else "nothing" for x in (want, got))
                if w != g: return f"{part}, number {i + 1}\n  python {json.dumps(w, ensure_ascii=False)[:700]}\n  port   {json.dumps(g, ensure_ascii=False)[:700]}"
        elif want[part] != got[part]: return f"{part}: python {want[part]}, port {got[part]}"
    return None


def spoiled(x):
    """Copies of `x` with one value changed or one item missing, in every place."""
    if isinstance(x, dict):
        for k in x: yield from ({**x, k: v} for v in spoiled(x[k])); yield {a: b for a, b in x.items() if a != k}
    elif isinstance(x, (list, tuple)):
        for i in range(len(x)): yield from ([*x[:i], v, *x[i + 1:]] for v in spoiled(x[i])); yield [*x[:i], *x[i + 1:]]
    elif isinstance(x, str): yield x + "!"
    else: yield (x or 0) + 1


async def main(examples, *only):
    fail = 0; root = os.path.dirname(H)
    with tempfile.TemporaryDirectory() as tmp:
        examples = repaired(examples, f"{tmp}/examples")
        env = {"EXAMPLES": examples, "PYTHONDONTWRITEBYTECODE": "1", "WEBHOOK_SSL_CERT": f"{tmp}/cert.pem", "WEBHOOK_SSL_PRIV": f"{tmp}/private.key", "APP_PAGES": f"{root}/examples/bots/src/web_app"}
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=127.0.0.1", "-addext", "subjectAltName=IP:127.0.0.1", "-addext", "basicConstraints=critical,CA:FALSE", "-keyout", env["WEBHOOK_SSL_PRIV"], "-out", env["WEBHOOK_SSL_CERT"]], check=True, capture_output=True)
        for name in only or TALKS:
            t = TALKS[name]; n = sum(isinstance(u, (dict, Post)) for u in t.steps)
            want, python = await talk(t, [sys.executable, f"{H}/e2e_python.py", f"{examples}/{t.python}", "SERVER"], env)
            got, port = await talk(t, [f"{os.environ.get('TARGET', root + '/target')}/bot_{name}"], env)
            did = len([x for x in want["did"] if x[0] not in ("run", "ok", "failed")]) if not n else len(want["did"]); least = t.least
            # Every process says which lines it didn't run: nobody ran those that all of them name.
            said = [line.strip() for line in python if line.startswith("NEVER RUN")]; runs = 1 if n else len(t.steps)
            skipped = [line for line in dict.fromkeys(said) if said.count(line) == runs and not line.endswith(t.never or ("\n",))]
            problem = first_difference(want, got)
            if did < least: problem = f"Python did only {did} things, at least {least} were expected\n{problem}"
            elif len(want["handled"]) != n: problem = f"Python finished {len(want['handled'])} of {n} updates\n{problem}"
            elif skipped: problem = "the conversation misses a part of the original\n  " + "\n  ".join(skipped) + f"\n{problem}"
            if os.environ.get("BREAK") and not problem:
                bad = list(spoiled(got)); passed = [b for b in bad if first_difference(want, b) is None]
                problem = f"{len(passed)} of {len(bad)} wrong values weren't noticed" if passed or not bad else None
                print(f"{name}: {len(bad)} wrong values, {len(bad) - len(passed)} noticed")
            fail += problem is not None
            print(f"{name}: {n or len(t.steps)} {'updates' if n else 'runs'}, {did} requests and responses by Python, {len(got['did']) if n else did} by the port, {sum(h[1] == 'handled' for h in want['handled'])} handled, exit {want['exit']}: {'DIFFERENT' if problem else 'equal'}", flush=True)
            if os.environ.get("SHOW"): print(*(json.dumps(x, ensure_ascii=False) for x in want["did"]), sep="\n")
            if problem: print(problem); print("python said:", "".join(python)[-900:]); print("port said:", "".join(port)[-1500:])
    return fail


if __name__ == "__main__":
    sys.exit(asyncio.run(main(os.path.abspath(sys.argv[1]), *sys.argv[2:])))
