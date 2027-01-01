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
    if os.environ.get("BREAK"): a[next(iter(a))] = None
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


def bson_cases():
    """JSON data as BSON bytes, and documents with every BSON type back to JSON and to the same bytes."""
    import bson, datetime
    from bson import Binary, Code, Decimal128, Int64, MaxKey, MinKey, ObjectId, Regex, Timestamp
    jobs, want = [], []
    for _ in range(N * 10):
        d = data()
        if R.random() < .1: d["big"] = R.choice([2**63, -2**63 - 1, 2**64])
        elif R.random() < .1: d["a\0b"] = 1
        if "big" in d and "\\u0000" in json.dumps(d): d = {"big": d["big"]}  # one reason to refuse at a time
        jobs.append(dict(op="bson", data=d)); want.append(attempt(lambda: bson.encode(d).hex()))
    run("json to bson", jobs, want)
    def special():
        return R.choice([ObjectId(R.randbytes(12)), datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=R.randrange(-10**12, 10**13)), Binary(R.randbytes(R.randrange(9)), R.choice([0, 5, 128])), Binary(R.randbytes(16), 4),
                         Binary(R.randbytes(5), 2), Decimal128(str(R.uniform(-1e9, 1e9))[:20]), Timestamp(R.randrange(2**32), R.randrange(2**32)), Regex("a.*ж", 2), MinKey(), MaxKey(), Code("f()"),
                         Code("f()", {"x": 1}), Int64(5), Int64(2**40), float("nan"), float("inf"), float("-inf"), R.randrange(-2**31, 2**31), 1.0])
    def doc(depth=0): return {text().replace("\0", "") or "k": (doc(depth + 1) if depth < 3 and R.random() < .2 else [special(), special()] if R.random() < .1 else special()) for _ in range(R.randrange(5))}
    jobs, want, plain = [], [], 0
    for _ in range(N * 10):
        raw = bson.encode(doc()); jobs.append(dict(op="unbson", bytes=raw.hex()))
        # A small Int64 comes back as an int32, like a Python int read from JSON; everything else keeps its type.
        d = bson.decode(raw, bson.CodecOptions(datetime_conversion=bson.DatetimeConversion.DATETIME_MS))
        def small(v): return isinstance(v, Int64) and -2**31 <= v < 2**31 or isinstance(v, dict) and any(map(small, v.values())) or isinstance(v, list) and any(map(small, v))
        want.append("changed" if small(d) else "same")
    p = subprocess.run([HOST], input=("\n".join(map(json.dumps, jobs)) + "\n").encode(), capture_output=True)
    got = [l.split(" ")[0] for l in p.stdout.decode().split("\n")[:-1]]
    if os.environ.get("BREAK"): want[0] += "#"
    bad = [(j["bytes"], w, g) for j, w, g in zip(jobs, want, got + ["<none>"] * len(jobs)) if w != g]
    results["bson types"] = (len(jobs), len(bad)); print(f"bson round trip of every type: {len(jobs)} cases, {len(jobs) - len(bad)} as expected, {len(bad)} differ")
    for x in bad[:2]: print("  ", *x)
    # Damaged documents must be refused by both or read by both, never crash the port.
    jobs, both = [], []
    for _ in range(N * 10):
        raw = bytearray(bson.encode(doc()))
        for _ in range(R.randrange(1, 4)): raw[R.randrange(len(raw))] = R.choice([0, 1, 255, R.randrange(256)])
        if R.random() < .3: raw = raw[:R.randrange(len(raw))]
        jobs.append(dict(op="unbson", bytes=bytes(raw).hex()))
    p = subprocess.run([HOST], input=("\n".join(map(json.dumps, jobs)) + "\n").encode(), capture_output=True)
    lines = p.stdout.decode().split("\n")[:-1]; refused = sum(l.startswith("!") for l in lines)
    results["damaged bson"] = (len(jobs), int(p.returncode != 0 or len(lines) != len(jobs)))
    print(f"damaged bson: {len(jobs)} documents, {len(lines)} answered without a crash ({refused} refused)")


def mongo_urls():
    from pymongo.uri_parser import parse_uri
    jobs, want = [], []
    for _ in range(N * 5):
        auth = R.choice(["", "", "u:p@", "u%2Cx:p%40%3Ass@", "u@", "@", "a:b:c@", "u:%D0%B6@"])
        hosts = ",".join(R.choice(["h", "Host.Example.com:5", "127.0.0.1:27018", "[::1]:9", "[::1]", "h:0", "h:x", "h:70000", ""] if R.random() < .2 else ["h", "h2:27019", "127.0.0.1", "[fe80::1]:5"]) for _ in range(R.choice([1, 1, 1, 2, 3])))
        path = R.choice(["", "/", "/db", "/my.coll"])
        q = R.sample(["authSource=x", "authMechanism=SCRAM-SHA-256", "replicaSet=rs0", "directConnection=true", "directConnection=false", "tls=true", "tls=false", "appName=me%20too", "connectTimeoutMS=5", "socketTimeoutMS=7",
                      "serverSelectionTimeoutMS=100", "maxPoolSize=3", "w=2", "w=majority", "journal=true", "wTimeoutMS=9", "retryWrites=true", "foo=1", "tls=maybe", "readPreference=primary"], R.choice([0, 0, 1, 2, 4]))
        if len({x.split("=")[0] for x in q}) < len(q): continue
        url = R.choice(["mongodb"] * 9 + ["http"]) + "://" + auth + hosts + path + ("?" + "&".join(q) if q and path else "")
        def expected():
            r = parse_uri(url); o = {k.lower(): v for k, v in r["options"].items()}
            if o.get("directconnection") and len(r["nodelist"]) > 1: raise ValueError("multiple hosts with directConnection")
            concern = {k: o[n] for k, n in (("wtimeout", "wtimeoutms"), ("j", "journal"), ("w", "w")) if n in o}
            ms = lambda name, default: round(o[name] * 1000) if name in o else default  # pymongo turns these into seconds
            return "|".join(map(str, [",".join(f"{h}:{p}" for h, p in r["nodelist"]), r["username"] or "", r["password"] or "", o.get("authsource") or r["database"] or "admin", o.get("replicaset", ""), str(o.get("directconnection", False)).lower(),
                str(o.get("tls", False)).lower(), o.get("appname", ""), ms("connecttimeoutms", 20000), ms("sockettimeoutms", 0), ms("serverselectiontimeoutms", 30000), o.get("maxpoolsize", 100), json.dumps(concern, separators=(",", ":"))]))
        jobs.append(dict(op="mongo_url", url=url))
        try: want.append(expected())
        except Exception: want.append("!")  # the texts differ, a refusal is a refusal
    lines = subprocess.run([HOST], input=("\n".join(map(json.dumps, jobs)) + "\n").encode(), capture_output=True).stdout.decode().split("\n")[:-1]
    got = ["!" if l.startswith("!") else l for l in lines]
    if os.environ.get("BREAK"): want[1] += "#"
    bad = [(j["url"], w, l) for j, w, g, l in zip(jobs, want, got, lines) if w != g]
    results["mongo urls"] = (len(jobs), len(bad) + (len(lines) != len(jobs)))
    print(f"mongo urls: {len(jobs)} cases, {len(jobs) - len(bad)} equal ({want.count('!')} refused by Python), {len(bad)} differ")
    for x in bad[:3]: print("  ", *x, sep="\n     ")


async def mongo_cases():
    """The same programs through pymongo, motor and the port, each on a fake server of its own."""
    import logging; logging.disable(logging.CRITICAL)
    sys.path.insert(0, H); from fake_mongo import FakeMongo, Failure, Partial
    from aiogram.fsm.storage.mongo import MongoStorage
    from aiogram.fsm.storage.pymongo import PyMongoStorage
    short = lambda out: SEP.join(p.split(", full error")[0].split(" (configured timeouts")[0] for p in out.split(SEP))
    bad = {"results": [], "documents": [], "requests": []}; total = requests = refused = 0
    for cls in (PyMongoStorage, MongoStorage):
        for i in range(N // 2):
            b = builder(); b["with_destiny"] |= R.random() < .8; steps = program(R.randrange(1, 20)); tail = R.choice(["", "/?w=majority", "/?w=2&journal=true&wTimeoutMS=50"])
            if R.random() < .8:  # names that make mongod refuse the update are the exception
                for s in steps:
                    if "data" in s: s["data"] = {k.replace(".", "_").replace("$", "_").replace("\0", "") or "k": v for k, v in s["data"].items()}
            fakes = [FakeMongo().start(), FakeMongo().start()]
            if R.random() < .2:
                kinds = [Failure(c, "X", f"made up {c}") for c in (50, 11000, 64, 2, 8000)]
                if R.random() < .5:  # reports inside a successful answer exist for writes only
                    steps = [dict(do="set_state", key=storage_key("default"), state="s") for _ in range(4)]
                    kinds = [Partial(writeErrors=[dict(index=0, code=c, errmsg=f"made up {c}")]) for c in (11000, 64, 2)] + [Partial(writeConcernError=dict(code=c, errmsg=f"made up {c}")) for c in (64, 100)] + \
                            [Partial(writeConcernError=dict(code=79, errmsg="late", errInfo=dict(wtimeout=True)))]
                fakes[0].fail_next = R.sample(kinds, R.randrange(1, 4)); fakes[1].fail_next = list(fakes[0].fail_next)
            st = cls.from_url(f"mongodb://127.0.0.1:{fakes[0].port}{tail}", key_builder=DefaultKeyBuilder(**b), db_name="db", collection_name="c")
            steps = [s for s in steps if s["do"] != "close"]  # a closed pymongo client can't be used again
            w = short(await perform(st, steps)); c = st.close()
            if asyncio.iscoroutine(c): await c
            job = dict(op="storage", kind="mongo", url=f"mongodb://127.0.0.1:{fakes[1].port}{tail}", db="db", collection="c", builder=b, steps=steps)
            g = subprocess.run([HOST], input=(json.dumps(job) + "\n").encode(), capture_output=True).stdout.decode()[:-1]
            if os.environ.get("BREAK") and i == 1: w += "#"; fakes[0].log[:1] = [b"x"]; fakes[0].data["x"] = 1
            w = w.replace("\n", "\\n"); total += 1; requests += len(fakes[0].log); refused += w.count("!")
            if w != g: bad["results"].append((job, w, g))
            if repr(fakes[0].data) != repr(fakes[1].data): bad["documents"].append((job, fakes[0].data, fakes[1].data))
            if fakes[0].log != fakes[1].log: bad["requests"].append((job, *next((x, y) for x, y in zip(fakes[0].log + [b""], fakes[1].log + [b""]) if x != y)))
            for f in fakes: f.stop()
    for k, v in bad.items():
        results["mongo " + k] = (total if k == "results" else 0, len(v))
        for x in v[:1]: print("  mongo", k, *map(lambda y: str(y)[:1200], x), sep="\n     ")
    print(f"mongo storage against the fake server: {total} programs, {requests} requests ({refused} steps refused by Python): {', '.join(f'{len(v)} differ in {k}' for k, v in bad.items())}")


async def mongo_connections():
    """Logins, lost connections and elections. Python is asked too where it can be."""
    sys.path.insert(0, H); from fake_mongo import FakeMongo, Failure, Partial
    from aiogram.fsm.storage.pymongo import PyMongoStorage
    from urllib.parse import quote_plus
    k = storage_key("default"); wrong = []; n = 0
    def port(url, steps):
        job = dict(op="storage", kind="mongo", url=url, builder=dict(prefix="fsm", separator=":", with_destiny=True), steps=steps)
        return subprocess.run([HOST], input=(json.dumps(job) + "\n").encode(), capture_output=True).stdout.decode()[:-1]
    def check(what, ok, *info):
        nonlocal n; n += 1
        if not ok: wrong.append((what, *info))
    once = [dict(do="set_state", key=k, state="x"), dict(do="get_state", key=k)]; good = f"ok{SEP}state x"
    for i in range(max(10, N // 10)):
        ascii_ = [chr(c) for c in range(32, 127)]; letters = ascii_ + list("жЁйßéñüőΩ漢字かなハングル한글Ặ")
        user = "".join(R.choice(ascii_) for _ in range(R.randrange(1, 9))); password = "".join(R.choice(letters) for _ in range(R.randrange(1, 12))); source = R.choice(["admin", "users"])
        f = FakeMongo(user, password, iterations=R.choice([4096, 15000]), skip_empty=i % 2 == 0).start(); auth = f"{quote_plus(user)}:{quote_plus(password)}@127.0.0.1:{f.port}/?authSource={source}"
        st = PyMongoStorage.from_url("mongodb://" + auth); check("pymongo logs in", await perform(st, once) == good); await st.close()
        f.data.clear(); g = port("mongodb://" + auth, once); check("login", g == good and f.auth_db == source, user, password, g)
        g = port(f"mongodb://{quote_plus(user)}:{quote_plus(password + 'x')}@127.0.0.1:{f.port}/?authSource={source}", once); check("wrong password", g.count("!OperationFailure: Authentication failed.") == 2, g); f.stop()
    f = FakeMongo("u", "p").start(); g = port(f"mongodb://127.0.0.1:{f.port}", once); check("no login", "!OperationFailure: command update requires authentication" in g, g)
    f = FakeMongo("u", "p", mechanisms=("SCRAM-SHA-1",)).start(); g = port(f"mongodb://u:p@127.0.0.1:{f.port}", once); check("only SCRAM-SHA-1", "has no SCRAM-SHA-256 credentials" in g, g)
    g = port("mongodb://u:\u2168@127.0.0.1:1", once); check("no server", "ServerSelection" in g or "normalization" in g, g)
    g = port("mongodb://127.0.0.1:1/?serverSelectionTimeoutMS=50", once); check("no server", g.startswith("!ServerSelectionTimeoutError: "), g)
    f = FakeMongo().start(); f.drop_next = 1; g = port(f"mongodb://127.0.0.1:{f.port}", once); check("a new connection that breaks is an error", g.startswith("!AutoReconnect: ") and g.endswith("state None"), g)
    # The connection is good once, then the server drops it while it is idle: nobody notices.
    f = FakeMongo().start(); orig = f.run; seen = []
    def run_(cmd, state):
        first = next(iter(cmd)); seen.append(first)
        if first == "find" and seen.count("find") == 1: f.drop_next = 1
        return orig(cmd, state)
    f.run = run_; g = port(f"mongodb://127.0.0.1:{f.port}", [once[1], *once]); check("a dropped idle connection is replaced", g == f"state None{SEP}{good}" and f.connections == 2, g, f.connections)
    # A replica set: the one that is asked first is a secondary that names the primary.
    a, b = FakeMongo().start(), FakeMongo().start(); names = [f"127.0.0.1:{x.port}" for x in (a, b)]
    role = lambda me, primary: (lambda: {"setName": "rs", "ismaster": names[me] == primary[0], "isWritablePrimary": names[me] == primary[0], "secondary": names[me] != primary[0], "hosts": names, "primary": primary[0], "me": names[me]})
    primary = [names[1]]; a.extra, b.extra = role(0, primary), role(1, primary)
    g = port(f"mongodb://{names[0]}/?replicaSet=rs", once); check("finds the primary", g == good and b.data and not a.data, g, a.data, b.data)
    g = port(f"mongodb://{names[0]}/?replicaSet=other&serverSelectionTimeoutMS=50", once); check("another replica set", "belongs to replica set 'rs', not 'other'" in g, g)
    g = port(f"mongodb://{names[0]}/?directConnection=true", [once[1]]); check("direct connection to a secondary", g == "state None" and a.log, g)
    # An election between two requests.
    steps = [*once, *once]; b.data.clear(); b.log.clear(); orig_b = b.run; count = [0]
    def elected(cmd, state):
        if next(iter(cmd)) in ("find", "update"):
            count[0] += 1
            if count[0] == 2: primary[0] = names[0]
            if count[0] >= 2: raise said
        return orig_b(cmd, state)
    # A real mongod reports it of the command, of the write or of the wait for the others.
    for said, at in ((Failure(10107, "NotWritablePrimary", "not primary"), 2), (Partial(writeErrors=[dict(index=0, code=10107, errmsg="Not primary while writing")]), 1), (Partial(writeConcernError=dict(code=11602, errmsg="stepped down")), 1)):
        primary[0] = names[1]; count[0] = 2 - at; a.data.clear(); b.data.clear(); b.run = elected; a.log.clear(); g = port(f"mongodb://{','.join(names)}/?replicaSet=rs", steps)
        check("follows an election", g == (f"ok{SEP}state None{SEP}{good}" if at == 2 else f"{good}{SEP}{good}") and len(a.log) == 5 - at, str(said.doc), g, len(a.log))
    f = FakeMongo(hello={"maxWireVersion": 5}).start(); g = port(f"mongodb://127.0.0.1:{f.port}/?serverSelectionTimeoutMS=50", once); check("an old server", "the server is too old" in g, g)
    results["mongo connections"] = (n, len(wrong)); print(f"mongo connections against the fake server: {n} checks, {len(wrong)} failed")
    for w in wrong[:5]: print("  ", *w, sep="\n     ")


def certificates(where):
    """A CA and a certificate of `localhost` and 127.0.0.1 signed by it."""
    def run_(*a): subprocess.run(["openssl", *a], cwd=where, check=True, capture_output=True)
    open(f"{where}/ext", "w").write("subjectAltName=DNS:localhost,IP:127.0.0.1\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n")
    run_("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", "ca.key", "-out", "ca.crt", "-days", "2", "-subj", "/CN=test ca", "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign")
    run_("req", "-newkey", "rsa:2048", "-nodes", "-keyout", "srv.key", "-out", "srv.csr", "-subj", "/CN=localhost")
    run_("x509", "-req", "-in", "srv.csr", "-CA", "ca.crt", "-CAkey", "ca.key", "-CAcreateserial", "-out", "srv.crt", "-days", "2", "-extfile", "ext")
    return open(f"{where}/ca.crt").read()


async def tls_and_contention(port, tls_port, ca, tmp):
    import ssl
    from redis.asyncio import Redis
    from aiogram.fsm.storage.redis import RedisEventIsolation
    from fake_mongo import FakeMongo
    wrong = []; n = 0
    def check(what, ok, *info):
        nonlocal n; n += 1
        if not ok: wrong.append((what, *info))
    def port_(kind, url, ca, steps):
        job = dict(op="storage", kind=kind, url=url, ca=ca, builder=dict(prefix="tls", separator=":", with_destiny=True), steps=steps)
        return subprocess.run([HOST], input=(json.dumps(job) + "\n").encode(), capture_output=True).stdout.decode()[:-1]
    k = storage_key("default"); big = {"big": "жЯ😀x" * 200_000, "n": list(range(5000))}
    steps = [dict(do="set_state", key=k, state="x"), dict(do="set_data", key=k, data=big), dict(do="get_state", key=k), dict(do="get_data", key=k)]
    good = f"ok{SEP}ok{SEP}state x{SEP}{json.dumps(big)}"
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(f"{tmp}/srv.crt", f"{tmp}/srv.key"); f = FakeMongo("u", "p", tls=ctx).start()
    for kind, plain, secure, good_error in (("redis", f"redis://127.0.0.1:{port}/3", f"rediss://HOST:{tls_port}/3", "ConnectionError"),
                                            ("mongo", f"mongodb://127.0.0.1:{FakeMongo().start().port}", f"mongodb://u:p@HOST:{f.port}/?tls=true&serverSelectionTimeoutMS=3000", "ServerSelectionTimeoutError")):
        g = port_(kind, plain, "", steps); check(f"{kind}: 2 MB of data", g == good, g[:200])
        for host in ("localhost", "127.0.0.1"): g = port_(kind, secure.replace("HOST", host), ca, steps); check(f"{kind}: TLS to {host}", g == good, g[:300])
        g = port_(kind, secure.replace("HOST", "localhost").replace("3000", "50"), "", steps[:1]); check(f"{kind}: a certificate nobody vouches for", g.startswith("!" + good_error), g[:300])
    started = time.time(); g = subprocess.run([HOST], input=(json.dumps(dict(op="cancel", url=f"redis://127.0.0.1:{port}/5")) + "\n").encode(), capture_output=True).stdout.decode().strip()
    check("a cancelled handler gives the lock back", g == "3 nothing" and time.time() - started < 10, g)
    # Four processes and three Python tasks add to one number under one lock.
    r = Redis(port=port, db=4); times, procs = 40, [subprocess.Popen([HOST], stdin=subprocess.PIPE, stdout=subprocess.PIPE) for _ in range(4)]
    for p in procs: p.stdin.write((json.dumps(dict(op="count", url=f"redis://127.0.0.1:{port}/4", times=times)) + "\n").encode()); p.stdin.close()
    iso = RedisEventIsolation(r, lock_kwargs=dict(timeout=60, sleep=.002))
    async def python():
        for _ in range(times):
            async with iso.lock(StorageKey(1, 1, 1)):
                v = int(await r.get("total") or 0); await asyncio.sleep(.001); await r.set("total", v + 1)
    await asyncio.gather(*(python() for _ in range(3)))
    said = [(await asyncio.to_thread(p.stdout.read)).decode().strip() for p in procs]; total = int(await r.get("total"))
    check("one lock for 4 processes of the port and 3 Python tasks", total == 7 * times and said == ["failed 0"] * 4, total, said); await r.aclose()
    results["tls and contention"] = (n, len(wrong)); print(f"tls, large data and contention: {n} checks, {len(wrong)} failed")
    for w in wrong: print("  ", *w, sep="\n     ")


async def main():
    bson_cases(); mongo_urls(); await mongo_cases(); await mongo_connections()
    keys(); strategies(); dumps(); groups(); redis_urls()
    jobs, want = await memory(); run("memory storage", jobs, want)
    if shutil.which("redis-server"):
        port = free_port(); tmp = tempfile.mkdtemp(prefix="diff_fsm_"); tls_port = free_port(); ca = certificates(tmp)
        server = subprocess.Popen(["redis-server", "--port", str(port), "--tls-port", str(tls_port), "--tls-cert-file", f"{tmp}/srv.crt", "--tls-key-file", f"{tmp}/srv.key", "--tls-ca-cert-file", f"{tmp}/ca.crt", "--tls-auth-clients", "no", "--bind", "127.0.0.1", "--save", "", "--appendonly", "no", "--dir", tmp], stdout=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try: socket.create_connection(("127.0.0.1", port), .2).close(); break
                except OSError: time.sleep(.05)
            await redis_cases(port); await redis_locks(port); await tls_and_contention(port, tls_port, ca, tmp)
        finally: server.terminate(); server.wait(); shutil.rmtree(tmp, ignore_errors=True)
    else: print("redis-server is not installed: Redis was NOT checked"); results["redis"] = (0, 1)
    wrong = {k: v for k, v in results.items() if v[1]}
    print(f"seed {SEED}: {sum(v[0] for v in results.values())} cases, {'all equal' if not wrong else f'differences in {sorted(wrong)}'}")
    sys.exit(bool(wrong))


if __name__ == "__main__": asyncio.run(main())
