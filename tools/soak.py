"""Runs an echo bot by polling against a local Bot API server and watches its memory. The next hundred updates come only
when the last ones are answered, so nothing piles up because the sender is faster.

    blood build bots.echo.main -o target/echo && python tools/soak.py target/echo [SECONDS] [USERS]
"""
import asyncio, json, os, random, subprocess, sys, time
from aiohttp import web
EXE = os.path.abspath(sys.argv[1]); SECONDS = float(sys.argv[2]) if len(sys.argv) > 2 else 60; USERS = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
ME = {f["wire"]: {"i64": 42, "str": "B"}.get(f["t"]["k"], False) for t in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api.json")))["types"] if t["name"] == "BotFullInfo" for f in t["fields"] if f["d"] is None}
 answered = 0; given = 0; gate = asyncio.Event(); methods = {}
async def api(req):
    global answered, given
    m = req.match_info["method"]; d = await req.post(); methods[m] = methods.get(m, 0) + 1
    if m == "getMe": r = {**ME, "is_bot": True, "username": "b"}
    elif m == "getUpdates":
        while answered < given: await asyncio.sleep(.001)
        r = []
        for _ in range(100):
            given += 1; u = random.randrange(USERS) + 1
            r.append({"update_id": given, "message": {"message_id": given, "date": 1700000000, "chat": {"id": u, "type": "private", "first_name": "A"}, "from": {"id": u, "is_bot": False, "first_name": "Имя"}, "text": "привет " * random.randrange(1, 60)}})
    else:
        answered += 1; r = {"message_id": answered, "date": 1, "chat": {"id": 1, "type": "private"}, "text": "x"} if m == "sendMessage" else {"message_id": answered} if m == "copyMessage" else True
    return web.json_response({"ok": True, "result": r})
async def main():
    app = web.Application(); app.router.add_route("*", "/bot{token}/{method}", api); run = web.AppRunner(app, access_log=None); await run.setup(); s = web.TCPSite(run, "127.0.0.1", 0); await s.start(); port = s._server.sockets[0].getsockname()[1]
    p = subprocess.Popen([EXE], env={**os.environ, "BOT_TOKEN": "42:TEST", "BOT_API": f"http://127.0.0.1:{port}", "NO_PROXY": "*"}, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL); t = time.time()
    rss = lambda: int(next(l for l in open(f"/proc/{p.pid}/status") if l.startswith("VmRSS")).split()[1]) / 1024
    while time.time() - t < SECONDS: await asyncio.sleep(SECONDS / 12); print(f"{answered:7d} answers, {rss():.1f} MB, threads {len(os.listdir(f'/proc/{p.pid}/task'))}", flush=True)
    p.terminate(); t = time.time()
    while p.poll() is None and time.time() - t < 15: await asyncio.sleep(.05)
    print("exit", p.poll(), f"in {time.time() - t:.2f} s", methods); p.kill(); os._exit(0)
asyncio.run(main())
