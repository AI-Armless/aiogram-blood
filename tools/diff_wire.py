"""The same Bot API calls made by Python aiogram and by the port against one local server; what
the server received must be equal. With `--proxy` the port goes through local proxies."""
import asyncio, json, os, re, subprocess, sys, tempfile
from aiohttp import web
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.methods import SendMessage
from aiogram.types import BufferedInputFile, FSInputFile, InputMediaPhoto, URLInputFile
H = os.path.dirname(os.path.abspath(__file__)); EXE = os.path.join(H, "..", "target", "wire")
LOG = []; MSG = {"message_id": 1, "date": 1, "chat": {"id": 1, "type": "private"}}
JPG = bytes(range(256)) * 700

async def api(req):
    m = req.match_info["method"]; form = []
    if m == "getMe":  # never logged: whether the server sees the client hang up depends on timing
        await asyncio.sleep(2); return web.json_response({})
    if req.content_type == "multipart/form-data":
        post = await req.post()
        for k, v in post.items():
            form.append((k, v if isinstance(v, str) else ["FILE", v.filename, v.content_type, v.file.read().hex()]))
    else: form = list((await req.post()).items())
    names = {}  # random attach names -> order
    for k, _ in form:
        if re.fullmatch(r"[\w-]{13,14}|file\d+", k) and k not in ("chat_id",) and any(f"attach://{k}" in str(v) for _, v in form): names[k] = f"#{len(names)}"
    norm = json.loads(re.sub("|".join(map(re.escape, names)) or "$^", lambda x: names[x[0]], json.dumps(form)))
    def js(v):  # the same JSON with other spaces is the same value
        try: return json.loads(v) if isinstance(v, str) and v[:1] in "[{" else v
        except ValueError: return v
    LOG.append([req.method, req.path, req.content_type, [[k, js(v)] for k, v in norm]])
    if m == "getFile": return web.json_response({"ok": True, "result": {"file_id": "f", "file_unique_id": "u", "file_path": "docs/x.bin"}})
    if dict(form).get("chat_id") == "403": return web.json_response({"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}, status=403)
    return web.json_response({"ok": True, "result": [MSG] if m == "sendMediaGroup" else MSG})
async def file(req):
    LOG.append([req.method, req.raw_path, "", []])
    if req.path.endswith("moved"): return web.Response(status=302, headers={"Location": "/a%20b.jpg?x=1"})
    if req.path.endswith("letters"): return web.Response(status=301, headers={"Location": "картинка 1.jpg?q=ж#x"})
    return web.Response(status=404) if req.path.endswith("missing") else web.Response(body=JPG)

async def python(base, path):
    out = []
    async with Bot("42:TESTTOKENTESTTOKENTESTTOKENTESTTOKEN", session=AiohttpSession(api=TelegramAPIServer.from_base(base)), default=DefaultBotProperties(parse_mode="HTML")) as bot:
        await bot.send_message(-100123, "привет & a+b=c% 😀\nline", disable_notification=True)
        await bot.send_document("@c", FSInputFile(path), caption="<b>q</b>")
        await bot.send_media_group(7, [InputMediaPhoto(media=BufferedInputFile(bytes([0, 255, 13, 10, 45, 45, 7]), 'a "b".bin'), caption="one"),
            InputMediaPhoto(media=URLInputFile(f"{base}/some.jpg", filename="u.jpg")), InputMediaPhoto(media="file_id")])
        await bot(SendMessage(chat_id=8, text="new", new_field={"a": [1, 2]}, other="x"))
        await bot.send_document(9, BufferedInputFile(b"nameless", ""))
        for place in ("moved", "deep/letters", "картинка 1.jpg?q=ж&b=a b", 'a%20b%zz"[1]"', "two//slashes#part"): await bot.send_document(9, URLInputFile(f"{base}/{place}"))
        out.append(f"downloaded {len((await bot.download('FILEID')).read())}")
        tell = lambda e: out.append(f"{type(e).__name__}: {e}")
        for call in (lambda: bot.send_message(403, "no"), lambda: bot.download_file("missing"), lambda: bot.get_me(request_timeout=0.3),
                     lambda: bot.send_document(1, FSInputFile("/nowhere/x")), lambda: bot.send_document(1, URLInputFile(f"{base}/missing", filename="u.jpg"))):
            try: await call()
            except Exception as e: tell(e)
    return out

class Proxy:
    """SOCKS4a/5 and HTTP CONNECT in one: tells them apart by the first byte."""
    def __init__(s, login=None): s.login, s.seen = login, []
    async def handle(s, r, w):
        try:
            b = await r.readexactly(1)
            if b == b"\x05":
                ms = await r.readexactly((await r.readexactly(1))[0])
                if s.login:
                    if 2 not in ms: w.write(b"\x05\xff"); return
                    w.write(b"\x05\x02"); await r.readexactly(1); u = await r.readexactly((await r.readexactly(1))[0]); p = await r.readexactly((await r.readexactly(1))[0])
                    ok = (u.decode(), p.decode()) == s.login; w.write(b"\x01" + (b"\0" if ok else b"\1"))
                    if not ok: return
                else: w.write(b"\x05\x00")
                _, _, _, t = await r.readexactly(4)
                host = ".".join(map(str, await r.readexactly(4))) if t == 1 else (await r.readexactly((await r.readexactly(1))[0])).decode()
                port = int.from_bytes(await r.readexactly(2), "big"); s.seen.append(("socks5", host, port)); ok = b"\x05\0\0\x01\0\0\0\0\0\0"
            elif b == b"\x04":
                await r.readexactly(1); port = int.from_bytes(await r.readexactly(2), "big"); ip = await r.readexactly(4); await r.readuntil(b"\0")
                host = (await r.readuntil(b"\0"))[:-1].decode() if ip[:3] == b"\0\0\0" else ".".join(map(str, ip)); s.seen.append(("socks4", host, port)); ok = b"\0\x5a" + b"\0" * 6
            else:
                head = (b + await r.readuntil(b"\r\n\r\n")).decode(); host, port = head.split()[1].rsplit(":", 1); port = int(port); s.seen.append(("http", host, port, "Proxy-Authorization" in head)); ok = b"HTTP/1.1 200 OK\r\n\r\n"
            r2, w2 = await asyncio.open_connection("127.0.0.1" if host == "bot.api.test" else host, port); w.write(ok)
            async def pipe(a, c):
                try:
                    while d := await a.read(65536): c.write(d); await c.drain()
                finally: c.close()
            await asyncio.gather(pipe(r, w2), pipe(r2, w), return_exceptions=True)
        except (asyncio.IncompleteReadError, ConnectionError): pass
        finally: w.close()

async def port(base, path, *proxy):
    p = await asyncio.create_subprocess_exec(EXE, base, path, *proxy, stderr=subprocess.PIPE)
    _, err = await asyncio.wait_for(p.communicate(), 60)
    return p.returncode, err.decode().strip().split("\n")

async def main():
    app = web.Application(client_max_size=2**30); app.router.add_post("/bot{token}/{method}", api); app.router.add_get("/{tail:.*}", file)
    run = web.AppRunner(app); await run.setup(); site = web.TCPSite(run, "127.0.0.1", 0); await site.start(); n = site._server.sockets[0].getsockname()[1]
    with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f: f.write(os.urandom(300_000) + b"\r\n--x")
    LOG.clear(); a = await python(f"http://127.0.0.1:{n}", f.name); want = list(LOG)
    LOG.clear(); code, b = await port(f"http://127.0.0.1:{n}", f.name); got = list(LOG)
    if os.environ.get("BREAK"): b = ["!" + x for x in b]; got[0][1] += "!"
    print("python:", a); print("blood: ", b, "exit", code)
    # Behind these words Python shows objects of aiohttp, and the port the reason.
    cut = lambda x: re.sub(r"(Can not write request body for \S+?/sendDocument|into the underlying connection).*", r"\1", x)
    a, b = list(map(cut, a)), list(map(cut, b))
    print(f"{sum(x == y for x, y in zip(a, b))} of {max(len(a), len(b))} results equal")
    bad = [(i, w, g) for i, (w, g) in enumerate(zip(want, got)) if w != g]
    print(f"{len(want)} requests by Python, {len(got)} by the port, {len(bad)} differ")
    for i, w, g in bad[:4]: print(i, str(w)[:700]); print(" ", str(g)[:700])
    failed = code or bad or a != b or len(want) != len(got)
    for name, chain, login in [("socks5", ["socks5://{}"], None), ("socks5+login", ["socks5://us%40er:p%3Aw@{}"], ("us@er", "p:w")), ("socks4", ["socks4://{}"], None), ("http", ["http://a:b@{}"], None), ("chain", ["http://{}", "socks5://{}"], None)]:
        proxies = [Proxy(login) for _ in chain]; urls = []
        for pr, u in zip(proxies, chain):
            s = await asyncio.start_server(pr.handle, "127.0.0.1", 0); urls.append(u.format("127.0.0.1:%d" % s.sockets[0].getsockname()[1]))
        LOG.clear(); code, b = await port(f"http://bot.api.test:{n}", f.name, ",".join(urls)); same = sum(g[1:] == w[1:] for w, g in zip(want, LOG))
        print(f"proxy {name}: exit {code}, {same}/{len(want)} requests equal, seen {[p.seen[0] if p.seen else None for p in proxies]}", "" if same == len(want) else b)
        failed = failed or code or same != len(want)
        if same != len(want): print("  python:", [w[1] for w in want]); print("  blood: ", [g[1] for g in LOG])
    await run.cleanup(); os.unlink(f.name); return bool(failed)
sys.exit(asyncio.run(main()))
