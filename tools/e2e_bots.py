"""End to end: the original Python examples and their ports poll one local Bot API server.

Each bot gets the same conversation; what it asks the server to do must be the same. The next
update is given out only after the bot has answered the one before it, as a person would do.
usage: tools/e2e_bots.py DIR_WITH_PYTHON_EXAMPLES      (needs target/bot_echo, target/bot_form, ...)
"""
import asyncio, importlib.util, json, os, signal, subprocess, sys, time
from aiohttp import web
H = os.path.dirname(os.path.abspath(__file__)); EX = sys.argv[1]
API = {t["name"]: t for t in json.load(open(os.path.join(H, "api.json")))["types"]}
ME = {**{f["wire"]: False for f in API["BotFullInfo"]["fields"] if f["d"] is None and f["t"]["k"] == "bool"}, "id": 42, "is_bot": True, "first_name": "T", "username": "testbot"}
U = {"id": 5, "is_bot": False, "first_name": "Ann <3", "last_name": "Lee"}
C = {"id": 5, "type": "private", "first_name": "Ann <3"}
def msg(i, **kw): return {"update_id": i, "message": {"message_id": i, "date": 1700000000 + i, "chat": C, "from": U, **kw}}
def text(i, t): return msg(i, text=t, **({"entities": [{"type": "bot_command", "offset": 0, "length": len(t.split()[0])}]} if t.startswith("/") else {}))
def words(*ts): return [text(i + 1, t) for i, t in enumerate(ts)]
TALKS = {
    "echo": ("echo_bot", [text(1, "/start"), text(2, "hi <b> & 😀"), msg(3, photo=[{"file_id": "s", "file_unique_id": "1", "width": 1, "height": 1}, {"file_id": "big", "file_unique_id": "2", "width": 9, "height": 9}], caption="a *b*", caption_entities=[{"type": "bold", "offset": 2, "length": 3}]),
        msg(4, sticker={"file_id": "st", "file_unique_id": "q", "type": "regular", "width": 1, "height": 1, "is_animated": False, "is_video": False}), msg(5, new_chat_title="x"), msg(6, dice={"emoji": "🎲", "value": 3}),
        msg(7, poll={"id": "p", "question": "q?", "options": [{"persistent_id": "a", "text": "a", "voter_count": 0}, {"persistent_id": "b", "text": "b", "voter_count": 1}], "total_voter_count": 1, "is_closed": False, "is_anonymous": True, "type": "regular", "allows_multiple_answers": False, "allows_revoting": False, "members_only": False})]),
    "form": ("finite_state_machine", words("hello", "/cancel", "/start", "Ann <i>", "maybe", "YES", "Python", "/start", "Bob", "no", "/start", "/start@testbot", "CANCEL", "cancel", "/start@other", "x")),
}
class Server:
    def __init__(s, updates): s.updates, s.log, s.given, s.last, s.done = updates, [], 0, time.monotonic(), asyncio.Event()
    async def api(s, req):
        m = req.match_info["method"]; form = dict(await req.post())
        if m == "getMe": return web.json_response({"ok": True, "result": ME})
        if m == "getUpdates":
            s.log.append(["getUpdates", {k: v for k, v in form.items() if k != "offset"}]) if not s.given else None
            off = int(form.get("offset", 0)); new = [u for u in s.updates if u["update_id"] >= off]
            if not new: 
                s.done.set(); await asyncio.sleep(1); return web.json_response({"ok": True, "result": []})
            while time.monotonic() - s.last < .15: await asyncio.sleep(.02)  # the bot is still busy
            s.given += 1; s.last = time.monotonic(); return web.json_response({"ok": True, "result": new[:1]})
        def js(v):
            try: return json.loads(v) if v[:1] in "[{" else v
            except ValueError: return v
        s.last = time.monotonic(); s.log.append([m, {k: js(v) for k, v in form.items()}])
        return web.json_response({"ok": True, "result": {"message_id": 100 + len(s.log), "date": 1, "chat": C, "text": "t"}})
async def serve(updates):
    s = Server(updates); app = web.Application(); app.router.add_post("/bot{t}/{method}", s.api); r = web.AppRunner(app); await r.setup()
    site = web.TCPSite(r, "127.0.0.1", 0); await site.start(); return s, r, f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
RUN = '''
import asyncio, sys, importlib.util, aiogram
from aiogram.client.telegram import TelegramAPIServer; from aiogram.client.session import base
base.PRODUCTION = TelegramAPIServer.from_base(sys.argv[2]); base.BaseSession.__init__.__defaults__ = (base.PRODUCTION, *base.BaseSession.__init__.__defaults__[1:])
spec = importlib.util.spec_from_file_location("ex", sys.argv[1]); m = importlib.util.module_from_spec(spec); sys.path.insert(0, sys.argv[1].rsplit("/", 1)[0]); spec.loader.exec_module(m); asyncio.run(m.main())
'''
async def talk(cmd, updates, extra):
    s, r, base = await serve(updates); env = {**os.environ, "BOT_TOKEN": "42:TEST", "BOT_API": base}
    p = subprocess.Popen([*cmd, *([base] if extra else [])], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try: await asyncio.wait_for(s.done.wait(), 40)
    except asyncio.TimeoutError: pass
    await asyncio.sleep(.5); p.send_signal(signal.SIGINT)
    try: out = (await asyncio.to_thread(p.communicate, None, 15))[0].decode()
    except subprocess.TimeoutExpired: p.kill(); out = "didn't stop: " + p.communicate()[0].decode()
    await r.cleanup(); return s.log, p.returncode, out
async def main():
    fail = 0
    for name, (py, updates) in TALKS.items():
        want, c1, o1 = await talk([sys.executable, "-c", RUN, f"{EX}/{py}.py"], updates, True); got, c2, o2 = await talk([f"{H}/../target/bot_{name}"], updates, False)
        same = want == got and len(want) > 1; fail += not same
        print(f"{name}: {len(updates)} updates, {len(want)} requests by Python (exit {c1}), {len(got)} by the port (exit {c2}): {'equal' if same else 'DIFFERENT'}")
        if not same:
            for w, g in zip(want + [None] * len(got), got + [None] * len(want)):
                if w != g: print("  python", json.dumps(w, ensure_ascii=False)[:600]); print("  port  ", json.dumps(g, ensure_ascii=False)[:600]); break
            print("port said:", o2[-1500:]); print("python said:", o1[-900:])
    return fail
if __name__ == "__main__": sys.exit(asyncio.run(main()))
