"""Differential test of the FSM: random cases go through Python aiogram and the port.

usage: tools/diff_fsm.py [cases] [seed]     (needs target/diff_fsm: blood build diff_fsm -o target/diff_fsm)

BREAK=1 spoils one expected answer in each group, to see that the comparison can fail.
Redis cases run against a real `redis-server` that this script starts on a free local port.
"""
import asyncio, json, os, random, shutil, socket, struct, subprocess, sys, tempfile, time
from aiogram.fsm.state import State, StatesGroup, StatesGroupMeta
from aiogram.fsm.storage.base import DefaultKeyBuilder, StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.fsm.strategy import FSMStrategy, apply_strategy

H = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = random.Random(SEED)
HOST = os.environ.get("DIFFHOST", os.path.join(H, "..", "target", "diff_fsm"))
WORDS = ["a", "", "state", "Form:age", "привет", "😀 x", 'q"uo\\te', "tab\t\r", "\x00\x01\x1f\x7f", "\u2028\u00e9", "\U0010ffff", "{}", "null", "0"]
SEP = "\x1f"
results = {}


def text():
    return R.choice(WORDS) if R.random() < .7 else "".join(chr(R.choice([R.randrange(32, 127), R.randrange(0x400, 0x460), R.randrange(0x1F600, 0x1F640)])) for _ in range(R.randrange(8)))


def number():
    c = R.randrange(6)
    if c == 0: return R.choice([0, 1, -1, 2**31, -2**31 - 1, 2**53, -2**63, 2**63 - 1])
    if c == 1: return R.randrange(-10**6, 10**6)
    if c == 2: return R.choice([0.0, -0.0, 1.0, 1e16, 1e15, 123456789012345680.0, 1e-4, 1e-5, 5e-324, 1.7976931348623157e308, .1 + .2, 100.0, 1e22, 1e21])
    if c == 3: return round(R.uniform(-1000, 1000), R.randrange(6))
    if c == 4:
        x = struct.unpack("d", struct.pack("Q", R.getrandbits(64)))[0]
        return x if x == x and abs(x) != float("inf") else 1.5
    return R.choice([-1, 1]) * R.random() * 10.0 ** R.randrange(-20, 25)


def value(depth=0):
    c = R.randrange(8 if depth < 3 else 5)
    if c == 0: return None
    if c == 1: return R.random() < .5
    if c == 2: return number()
    if c in (3, 4): return text()
    if c in (5, 6): return {text(): value(depth + 1) for _ in range(R.randrange(4))}
    return [value(depth + 1) for _ in range(R.randrange(4))]


def data(size=5): return {text() or "k": value() for _ in range(R.randrange(size))}


def storage_key(destiny=None):
    return dict(bot_id=R.choice([42, 7, 0]), chat_id=R.choice([-1001234567890, 5, 0, -1, 2**52]), user_id=R.choice([1, 2, 5, -3]),
                thread_id=R.choice([None, None, 0, 1, 77]), business_connection_id=R.choice([None, None, "", "bc-1", "ж:1"]),
                destiny=destiny or R.choice(["default", "default", "scenes_history", "", "d:x"]), is_guest=R.random() < .3)


def builder():
    return dict(prefix=R.choice(["fsm", "", "bot:fsm", "ж"]), separator=R.choice([":", ":", "", "/", "::"]), with_bot_id=R.random() < .5,
                with_business_connection_id=R.random() < .5, with_destiny=R.random() < .7, with_guest=R.random() < .7)


def attempt(f):
    try: return f()
    except Exception as e: return f"!{type(e).__name__}: {e}"


def run(name, jobs, want, raw=False):
    """Sends the jobs to the port and counts what comes back different."""
    want = [w.replace("\n", "\\n") for w in want]
    if os.environ.get("BREAK"): want[len(want) // 2] += "#"
    lines = jobs if raw else [json.dumps(j) for j in jobs]
    p = subprocess.run([HOST], input=("\n".join(lines) + "\n").encode(), capture_output=True, timeout=600)
    got = p.stdout.decode().split("\n")[:-1]
    if p.returncode or len(got) != len(jobs): print(f"{name}: exit {p.returncode}, {len(got)} answers for {len(jobs)} jobs: {p.stderr.decode()[-800:]}")
    bad = [(j, w, g) for j, w, g in zip(lines, want, got + ["<none>"] * len(jobs)) if w != g]
    refused = sum(w.startswith("!") for w in want)
    results[name] = (len(jobs), len(bad))
    print(f"{name}: {len(jobs)} cases, {len(jobs) - len(bad)} equal ({refused} refused by Python), {len(bad)} differ")
    for j, w, g in bad[: int(os.environ.get("SHOW", 2))]: print("  job ", j[:900], "\n  want", repr(w[:1500]), "\n  got ", repr(g[:1500]))


def keys():
    jobs, want = [], []
    for _ in range(N * 20):
        b, k, part = builder(), storage_key(), R.choice(["data", "state", "lock", None])
        jobs.append(dict(op="key", builder=b, key=k, part=part))
        want.append(attempt(lambda: DefaultKeyBuilder(**b).build(StorageKey(**k), part)))
    run("key builder", jobs, want)


def strategies():
    jobs, want = [], []
    for _ in range(N * 5):
        s, c, u, t = R.choice(list(FSMStrategy)), R.randrange(-10**13, 10**13), R.randrange(10**11), R.choice([None, 0, 1, 99])
        jobs.append(dict(op="strategy", strategy=s.name, chat_id=c, user_id=u, thread_id=t))
        want.append(" ".join(map(str, apply_strategy(s, c, u, t))))
    run("strategy", jobs, want)


def dumps():
    def odd():  # spellings of numbers that Python reads but never writes
        d = str(R.randrange(0, 10**R.randrange(1, 25)))
        d = ("-" if R.random() < .3 else "") + d
        if R.random() < .6: d += "." + "".join(R.choice("0123456789") for _ in range(R.randrange(1, 22)))
        if R.random() < .5: d += R.choice("eE") + R.choice(["", "+", "-"]) + str(R.randrange(0, 330)).zfill(R.randrange(1, 4))
        return d
    jobs, want = [], []
    for _ in range(N * 20):
        if R.random() < .5: raw = json.dumps(data(), ensure_ascii=R.random() < .5)
        else: raw = "{" + ", ".join(f'"k{i}": {odd()}' for i in range(R.randrange(1, 4))) + "}"
        jobs.append('{"op":"dumps","data":' + raw + "}")
        want.append(json.dumps(json.loads(raw)))
    run("json.dumps", jobs, want, raw=True)


def groups():
    names = ["A", "B", "Form", "Inner", "Ж"]
    def tree(depth=0):
        states = []
        for attr in R.sample(["name", "age", "x", "y", "ж"], R.randrange(4)):
            states.append(dict(attr=attr, state=R.choice([None, None, "custom", "*", "x"]), group=R.choice([None, None, None, "Form", "Other"])))
        kids = [tree(depth + 1) for _ in range(R.randrange(3) if depth < 3 else 0)]
        seen = {}
        for k in kids: seen[k["name"]] = k
        return dict(name=R.choice(names), states=states, children=list(seen.values()))
    def build(t):
        ns = {s["attr"]: State(s["state"], group_name=s["group"]) for s in t["states"]}
        for c in t["children"]: ns["Child_" + c["name"]] = build(c)
        return StatesGroupMeta(t["name"], (StatesGroup,), ns)
    def describe(g, probes, out):
        cs = lambda x: ",".join(c.__full_group_name__ for c in x)
        out.append(f"{g} parent={g.__parent__.__full_group_name__ if g.__parent__ else None} root={g.get_root().__full_group_name__} own={','.join(map(str, g.__states__))} "
                   f"all={','.join(g.__all_states_names__)} direct={cs(g.__childs__)} below={cs(g.__all_childs__)} probes={''.join(str(int(g()(None, p))) for p in probes)}")
        for c in g.__childs__: describe(c, probes, out)
    jobs, want = [], []
    for _ in range(N * 4):
        t = tree(); g = build(t); known = list(g.__all_states_names__)
        probes = [None, "", "x", *R.sample(known, min(4, len(known))), *(k + "x" for k in known[:1])]
        out = []; describe(g, probes, out)
        jobs.append(dict(op="group", tree=t, probes=probes)); want.append(" | ".join(out))
    run("states groups", jobs, want)


def program(size, allow_empty_name=True):
    """Random operations on a few records."""
    ks = [storage_key() for _ in range(R.randrange(1, 4))]; out = []
    for _ in range(size):
        k = R.choice(ks)
        do = R.choice(["set_state", "set_state", "get_state", "set_data", "get_data", "get_value", "update_data", "update_data", "close"])
        s = dict(do=do, key=k)
        if do == "set_state": s["state"] = R.choice([None, text()])
        if do == "set_data": s["data"] = R.choice([{}, data()])
        if do == "update_data": s["data"] = data(3)
        if do == "get_value": s["name"] = text()
        out.append(s)
    return out


async def perform(storage, steps):
    out = []
    for s in steps:
        k = StorageKey(**s["key"])
        async def one():
            match s["do"]:
                case "set_state": await storage.set_state(k, s["state"]); return "ok"
                case "get_state": return f"state {await storage.get_state(k)}"
                case "set_data": await storage.set_data(k, s["data"]); return "ok"
                case "get_data": return json.dumps(await storage.get_data(k))
                case "get_value":
                    miss = "\x02missing"; v = await storage.get_value(k, s["name"], miss)
                    return "None" if v == miss else json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                case "update_data": return json.dumps(await storage.update_data(k, s["data"]))
                case "close": await storage.close(); return "ok"
        try: out.append(await one())
        except Exception as e: out.append(f"!{type(e).__name__}: {e}")
    return SEP.join(out)


async def memory():
    jobs, want = [], []
    for _ in range(N * 2):
        steps = program(R.randrange(1, 25))
        jobs.append(dict(op="storage", kind="memory", builder=builder(), steps=steps))
        want.append(await perform(MemoryStorage(), steps))
    return jobs, want


def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]


async def redis_cases(port):
    """Python writes to database 0 and the port to database 1; then the databases are compared."""
    from redis.asyncio import Redis
    jobs, want = [], []
    for i in range(N * 2):
        b = builder() | dict(prefix=f"case{i}"); ttl = R.choice([None, None, 1000, 100000])
        if R.random() < .8: b["with_destiny"] = True
        steps = program(R.randrange(1, 25))
        st = RedisStorage.from_url(f"redis://127.0.0.1:{port}/0", key_builder=DefaultKeyBuilder(**b), state_ttl=ttl, data_ttl=ttl)
        jobs.append(dict(op="storage", kind="redis", url=f"redis://127.0.0.1:{port}/1", builder=b, ttl=ttl, steps=steps))
        want.append(await perform(st, steps)); await st.close()
    run("redis storage", jobs, want)
    # What Python wrote, read by the port.
    reads = []
    expect = []
    for j in jobs:
        ks = {json.dumps(s["key"]): s["key"] for s in j["steps"]}
        steps = [dict(do=do, key=k) for k in ks.values() for do in ("get_state", "get_data")]
        st = RedisStorage.from_url(f"redis://127.0.0.1:{port}/0", key_builder=DefaultKeyBuilder(**j["builder"]))
        reads.append(j | dict(url=f"redis://127.0.0.1:{port}/0?protocol=3", steps=steps)); expect.append(await perform(st, steps)); await st.close()
    run("redis records written by Python", reads, expect)
    async def snapshot(db):
        r = Redis(port=port, db=db); out = {}
        async for k in r.scan_iter(count=1000):
            ttl = await r.ttl(k); out[k] = (await r.get(k), "no ttl" if ttl < 0 else "ttl>50000" if ttl > 50000 else "ttl")
        await r.aclose(); return out
    a, b = await snapshot(0), await snapshot(1)
    diff = [k for k in a.keys() | b.keys() if a.get(k) != b.get(k)]
    print(f"redis database: {len(a)} records by Python, {len(b)} by the port, {len(diff)} differ in bytes")
    results["redis database"] = (len(a), len(diff))
    for k in diff[:2]: print("  ", k, a.get(k), b.get(k))


class Monitor:
    """Every command the server got, from `MONITOR`, without those that set a connection up."""
    def __init__(self, port):
        import threading
        self.sock = socket.create_connection(("127.0.0.1", port)); self.sock.sendall(b"MONITOR\r\n"); self.lines = []
        self.file = self.sock.makefile("rb"); self.file.readline()
        def read():
            for l in iter(self.file.readline, b""): self.lines.append(l)
        threading.Thread(target=read, daemon=True).start()
        self.side = socket.create_connection(("127.0.0.1", port))
    def take(self):
        mark = b"mark%d" % R.getrandbits(60); self.side.sendall(b"ECHO " + mark + b"\r\n"); self.side.recv(100)
        while not any(mark in l for l in self.lines): time.sleep(.002)
        seen, self.lines = self.lines, []
        return seen


def commands(raw):
    """MONITOR lines as argument lists; tokens of locks get a common name."""
    import re
    out = []
    for l in raw:
        args = re.findall(rb'"((?:[^"\\\\]|\\\\.)*)"', l.split(b"] ", 1)[1])
        if args[0].upper() in (b"CLIENT", b"SELECT", b"HELLO", b"AUTH", b"ECHO", b"MONITOR") or b" lua]" in l: continue
        args[0] = args[0].upper()
        out.append(b" ".join(b"<token>" if re.fullmatch(rb"[0-9a-f]{32}", a) else a for a in args).decode())
    return out


async def redis_locks(port):
    """Locks with bodies that lose them, and the commands both clients send for it."""
    from redis.asyncio import Redis
    from aiogram.fsm.storage.redis import RedisEventIsolation
    jobs, want = [], []; admin = Redis(port=port, db=2)
    for i in range(max(20, N // 3)):
        b = builder() | dict(prefix=f"lock{i}", with_destiny=True); k = storage_key(); name = DefaultKeyBuilder(**b).build(StorageKey(**k), "lock")
        o = dict(timeout=R.choice([None, 0, 50, 60000]), sleep=R.choice([10, 20]), blocking=R.random() < .7, blocking_timeout=R.choice([0, 35, 500]))
        o["raise"] = R.random() < .6
        jobs.append(dict(op="lock", url=f"redis://127.0.0.1:{port}/2", builder=b, key=k, name=name, body=R.choice(["none", "drop", "steal", "fail", "wait"]), held=R.choice([None, None, 60, 100000]), **o))
    async def expected(j):
        kw = dict(timeout=None if j["timeout"] is None else j["timeout"] / 1000, sleep=j["sleep"] / 1000, blocking=j["blocking"], blocking_timeout=j["blocking_timeout"] / 1000, raise_on_release_error=j["raise"])
        r = Redis(port=port, db=2); iso = RedisEventIsolation(r, DefaultKeyBuilder(**j["builder"]), kw); runs = 0; out = "done"
        try:
            async with iso.lock(StorageKey(**j["key"])):
                runs += 1
                match j["body"]:
                    case "drop": await r.delete(j["name"])
                    case "steal": await r.set(j["name"], "somebody else")
                    case "fail": out = "failed boom"
                    case "wait": await asyncio.sleep(.12)
            return f"{runs} {out}"
        except Exception as e: return f"!{type(e).__name__}: {e}"
        finally: await r.aclose()
    async def prepare(j):
        await admin.flushdb()
        if j["held"]: await admin.set(j["name"], "held", px=j["held"])
    left = lambda v: v if v in (None, b"held", b"somebody else") else b"<token>"
    seen = {"py": [], "port": []}; rest = {"py": [], "port": []}; mon = Monitor(port); got = []
    for j in jobs:
        await admin.script_flush(); await prepare(j); mon.take()
        want.append(await expected(j)); seen["py"].append(commands(mon.take())); rest["py"].append(left(await admin.get(j["name"])))
    bad = []
    for n, j in enumerate(jobs):
        await admin.script_flush(); await prepare(j); mon.take()
        g = subprocess.run([HOST], input=(json.dumps(j) + "\n").encode(), capture_output=True).stdout.decode()[:-1]
        seen["port"].append(commands(mon.take())); rest["port"].append(left(await admin.get(j["name"])))
        # How often a waiter asks depends on the clock, so runs of the same attempt count once.
        once = lambda c: [x for i, x in enumerate(c) if i == 0 or x != c[i - 1]]
        a, b = (want[n], once(seen["py"][n]), rest["py"][n]), (g, once(seen["port"][n]), rest["port"][n])
        if os.environ.get("BREAK") and n == 3: a = (a[0] + "#", *a[1:])
        if a != b: bad.append((j, a, b))
    await admin.aclose(); results["redis locks"] = (len(jobs), len(bad))
    print(f"redis locks: {len(jobs)} cases, {len(jobs) - len(bad)} equal in outcome, commands and what is left in Redis ({sum(w[0] == '!' for w in want)} refused by Python), {len(bad)} differ")
    for x in bad[:3]: print("  ", *x, sep="\n   ")


def redis_urls():
    from redis.asyncio.connection import parse_url
    from redis.asyncio import ConnectionPool
    jobs, want = [], []
    for _ in range(N * 5):
        auth = R.choice(["", "", "user@", "user:p%40ss@", ":secret@", "u%3Aser:%D0%B6@"])
        host = R.choice(["localhost", "Redis.Example.COM", "127.0.0.1", "[::1]", ""])
        port = R.choice(["", ":6380", ":0"]) if host else ""
        path = R.choice(["", "/", "/0", "/3", "/x", "/1/"])
        q = [R.choice(["db=5", "protocol=3", "protocol=2", "client_name=me", "socket_timeout=2.5", "socket_connect_timeout=1", "max_connections=7",
                       "db=x", "username=quser", "password=qpass", "socket_keepalive=True", "db=", "health_check_interval=5"]) for _ in range(R.choice([0, 0, 1, 2, 3]))]
        url = R.choice(["redis", "redis", "rediss", "http"]) + "://" + auth + host + port + path + ("?" + "&".join(q) if q else "")
        def expected():
            k = parse_url(url); ms = lambda s: int(s * 1000) if s else 0
            mc = k.pop("max_connections", None) or 2**31
            return "|".join(map(str, [k.get("host", "localhost").strip("[]"), k.get("port", 6379), k.get("db", 0), k.get("username", ""), k.get("password", ""), k.get("client_name", ""),
                k.get("protocol", 2), ms(k.get("socket_timeout")), ms(k.get("socket_connect_timeout", k.get("socket_timeout"))), mc, "tls" if url.startswith("rediss") else "plain"]))
        jobs.append(dict(op="redis_url", url=url)); want.append(attempt(expected))
    run("redis urls", jobs, want)


async def main():
    keys(); strategies(); dumps(); groups(); redis_urls()
    jobs, want = await memory(); run("memory storage", jobs, want)
    if shutil.which("redis-server"):
        port = free_port(); tmp = tempfile.mkdtemp(prefix="diff_fsm_")
        server = subprocess.Popen(["redis-server", "--port", str(port), "--bind", "127.0.0.1", "--save", "", "--appendonly", "no", "--dir", tmp], stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try: socket.create_connection(("127.0.0.1", port), .2).close(); break
                except OSError: time.sleep(.05)
            await redis_cases(port); await redis_locks(port)
        finally: server.terminate(); server.wait(); shutil.rmtree(tmp, ignore_errors=True)
    else: print("redis-server is not installed: Redis was NOT checked"); results["redis"] = (0, 1)
    wrong = {k: v for k, v in results.items() if v[1]}
    print(f"seed {SEED}: {sum(v[0] for v in results.values())} cases, {'all equal' if not wrong else f'differences in {sorted(wrong)}'}")
    sys.exit(bool(wrong))


if __name__ == "__main__": asyncio.run(main())
