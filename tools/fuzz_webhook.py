"""Sends broken HTTP requests and broken updates to a running webhook server and sees that it lives and still answers.

    blood build diff_dispatch.live.main -o target/live && python tools/fuzz_webhook.py [REQUESTS] [SEED]
"""
import http.client, json, os, random, signal, socket, subprocess, sys, threading, time
ARGS = sys.argv[1:]; src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "check_live.py")).read()
exec(src[:src.index("\ndef post(")])  # Process
N = int(ARGS[0]) if ARGS else 3000; R = random.Random(int(ARGS[1]) if len(ARGS) > 1 else 1)
UPDATE = {"update_id": 1, "message": {"message_id": 1, "date": 1, "chat": {"id": 5, "type": "private"}, "from": {"id": 5, "is_bot": False, "first_name": "A"}, "text": "hi"}}
JUNK = [b"\xff\xfe", b"\x00", "ы😀".encode(), b"\r\n", b"%", b"%zz", b":", b" ", b"\xed\xa0\x80", b"9" * 30, b"-1", b"{" * 300, b"A" * 9000]
def spoil(b):
    for _ in range(R.randrange(4)):
        i = R.randrange(len(b) + 1); how = R.randrange(4)
        b = b[:i] + R.choice(JUNK) + b[i:] if how == 0 else b[:i] + b[i + R.randrange(1, 9):] if how == 1 else b[:i] + bytes([R.randrange(256)]) + b[i + 1:] if how == 2 else b[:i] if R.random() < .3 else b
    return b
def body():
    k = R.randrange(7); u = json.loads(json.dumps(UPDATE))
    if k == 0: return R.choice([b"", b"null", b"[]", b"1", b'"x"', b"{}", b'{"update_id": null}', b'{"update_id": 1e400}', b"[" * 100000, b'{"a":' * 50000])
    if k == 1: u["message"][R.choice(["date", "message_id"])] = R.choice([2**63 - 1, -2**63, 2**64, 1e300, "x", None, [], True])
    if k == 2: u["message"].update(text="/start" + R.choice(["ы", "😀", "@", "\ud800", " " * 5000]) * R.randrange(1, 40), entities=[{"type": "bold", "offset": R.choice([-5, 0, 2**62]), "length": R.choice([0, -1, 2**62, 7])}])
    if k == 3: u["message"]["text"] = R.choice(["slow", "fast", "fail", "x" * 100000])
    b = json.dumps(u, ensure_ascii=R.random() < .5).encode("utf-8", "surrogatepass")
    return spoil(b) if k > 3 else b
def request():
    b = body(); head = [b"%s %s HTTP/%s" % (R.choice([b"POST"] * 8 + [b"GET", b"PUT", b"BREW", b""]), R.choice([b"/go"] * 8 + [b"/", b"/go?x=%ff", "/ы".encode(), b"/" + b"a" * 9000, b"*", b"//go", b"/../go", b"/%00"]), R.choice([b"1.1"] * 8 + [b"1.0", b"9.9", b"2"])), b"Host: x"]
    head.append(R.choice([b"Content-Length: %d" % len(b)] * 8 + [b"Content-Length: 99999999999999999999", b"Content-Length: -1", b"Content-Length: 5", b"Transfer-Encoding: chunked", b""]))
    for _ in range(R.randrange(3)): head.append(R.choice([b"X-Forwarded-For: " + R.choice([b"1.2.3.4", b"\xff", b"::1", b"999.1.1.1", b","]), b"X-Telegram-Bot-Api-Secret-Token: \xd1\x8b", b"Content-Type: text/\xff", b"Expect: 100-continue", b"Connection: close", b"A" * 20000 + b": b", b"Cookie", b"Content-Encoding: gzip"]))
    raw = b"\r\n".join(head) + b"\r\n\r\n" + b
    return spoil(raw) if R.random() < .2 else raw
def healthy():
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20); c.request("POST", "/go", json.dumps(UPDATE), {"Content-Type": "application/json"}); return c.getresponse().status
p = Process("webhook", 5); port = int(p.wait_for("port ").split()[-1]); answers = {}; last = []
for n in range(N):
    raw = request(); last = (last + [raw])[-20:]
    try:
        s = socket.create_connection(("127.0.0.1", port), timeout=5); s.settimeout(.25 if R.random() < .9 else .01); s.sendall(raw)
        try: got = s.recv(200)[9:12].decode(errors="replace") or "closed"
        except TimeoutError: got = "waits for more"
        s.close()
    except ConnectionRefusedError: got = "dead"
    except OSError: got = "closed"
    answers[got] = answers.get(got, 0) + 1
    if got == "dead" or p.p.poll() is not None:
        print("the server is gone after request", n, "exit", p.p.poll(), *p.lines[-12:], *(x[:600] for x in last[-5:]), sep="\n"); sys.exit(1)
print(N, "requests, answers:", dict(sorted(answers.items(), key=lambda x: -x[1])))
ok = healthy() == 200; code, took = p.stop(); print("still answers:", ok, "- stops with", code, f"in {took:.1f} s"); sys.exit(not ok or code != 0)
