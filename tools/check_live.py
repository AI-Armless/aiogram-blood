"""Runs polling and the webhook server as real processes: threads, sockets and signals of the system.

    blood build diff_dispatch.live.main -o target/live && python tools/check_live.py
"""
import http.client, json, os, signal, subprocess, sys, threading, time

EXE = os.environ.get("LIVE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "target", "live"))
failed = []


class Process:
    def __init__(self, mode, seconds):
        self.p = subprocess.Popen([EXE, mode, str(seconds)], stderr=subprocess.PIPE, text=True)
        self.lines = []
        threading.Thread(target=lambda: self.lines.extend(iter(lambda: self.p.stderr.readline().rstrip("\n") or None, None)), daemon=True).start()

    def wait_for(self, text, limit=10):
        end = time.time() + limit
        while time.time() < end:
            for line in list(self.lines):
                if line and text in line: return line
            time.sleep(.01)
        raise SystemExit(f"no {text!r} in {self.lines}")

    def stop(self, sig=signal.SIGTERM):
        start = time.time(); self.p.send_signal(sig); code = self.p.wait(15); time.sleep(.1)
        return code, time.time() - start - .1


def check(name, ok, *why):
    print("ok  " if ok else "FAIL", name, *(why if not ok else ()))
    if not ok: failed.append(name)


def order(lines, *parts):
    at = -1
    for part in parts:
        found = [i for i, x in enumerate(lines) if x and part in x and i > at]
        if not found: return False
        at = found[0]
    return True


def post(port, path, text):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    c.request("POST", path, json.dumps({"update_id": 1, "message": {"message_id": 1, "date": 1, "chat": {"id": 1, "type": "private"}, "text": text}}))
    r = c.getresponse(); return r.status, r.read().decode()


# A handler takes one second. The signal comes while it runs.
for sig, name in ((signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "SIGINT")):
    p = Process("polling", 5); p.wait_for("start slow"); time.sleep(.1)
    code, took = p.stop(sig)
    check(f"polling waits for the handler after {name}", code == 0 and took < 2 and order(p.lines, "start slow", f"Received {name} signal", "Polling stopped for bot", "Waiting up to 5 seconds for 1", "end slow", "call sendMessage", "Polling stopped", "shutdown down", "returned"), code, took, p.lines)
p = Process("polling", 0); p.wait_for("start slow"); code, took = p.stop()
check("polling cancels it with a timeout of 0", code == 0 and took < .6 and order(p.lines, "Waiting up to 0", "1 update(s) were not handled within 0 seconds", "cancelled slow", "shutdown down", "returned"), code, took, p.lines)
p = Process("polling", -1); p.wait_for("start slow"); code, took = p.stop()
check("without a timeout it is cancelled after the callbacks", code == 0 and took < .6 and order(p.lines, "Polling stopped for bot", "shutdown down", "cancelled slow", "returned"), code, took, p.lines)

p = Process("webhook", 5); port = int(p.wait_for("port ").split()[-1])
start = time.time(); got = [None] * 20
threads = [threading.Thread(target=lambda i=i: got.__setitem__(i, post(port, "/wait", f"n{i}"))) for i in range(20)]
[t.start() for t in threads]; [t.join() for t in threads]; took = time.time() - start
check("20 requests wait for their handlers at once and get their own answers", took < 3 and all(g[0] == 200 and f'name="text"\r\n\r\nn{i}\r\n' in g[1] for i, g in enumerate(got)), took, got[:2])
start = time.time(); r = post(port, "/go", "slow"); took = time.time() - start
check("in the background the answer comes at once", r == (200, "{}") and took < .5, r, took)
code, took = p.stop()
check("the server waits for the background after SIGTERM", code == 0 and took < 3 and order(p.lines, "start slow", "Waiting up to 5 seconds for 1", "end slow", "call sendMessage", "shutdown down", "returned"), code, took, p.lines[-8:])
p = Process("webhook", -1); port = int(p.wait_for("port ").split()[-1]); post(port, "/go", "slow"); p.wait_for("start slow"); code, took = p.stop(signal.SIGINT)
check("or cancels it after the callbacks", code == 0 and took < .9 and order(p.lines, "shutdown down", "cancelled slow", "returned"), code, took, p.lines[-8:])
print(f"{8 - len(failed)} of 8 passed"); sys.exit(bool(failed))
