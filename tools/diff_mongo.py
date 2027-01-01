"""The storages of MongoDB against a REAL server: the same programs through Python aiogram and through the port.

usage: MONGOD=/path/to/mongod tools/diff_mongo.py [PROGRAMS] [SEED]     (needs target/diff_fsm)

Starts servers of its own on free local ports, in a temporary directory: one alone, one with users (SCRAM-SHA-256), one that
takes only TLS, and a replica set of three that elects another primary while the port is writing. Compared after every
program: what each step answered (values, or class and text of the error) and the documents that the server keeps, byte by byte.
BREAK=1 spoils an answer and a document, to see that this is noticed.
"""
import asyncio, json, logging, os, shutil, signal, socket, subprocess, sys, tempfile, threading, time
ARGS = sys.argv[1:]; sys.argv = [sys.argv[0], *(ARGS + ["200", "1"][len(ARGS):])[:2]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bson, pymongo
import diff_fsm as F
from diff_fsm import HOST, N, R, SEP, StorageKey, builder, certificates, perform, program, storage_key
from aiogram.fsm.storage.base import DefaultKeyBuilder
from aiogram.fsm.storage.mongo import MongoStorage
from aiogram.fsm.storage.pymongo import PyMongoStorage
from urllib.parse import quote_plus
logging.disable(logging.CRITICAL); MONGOD = os.environ.get("MONGOD", "mongod"); running = []; wrong = []; checks = 0

def free_port():
    with socket.socket() as s: s.bind(("127.0.0.1", 0)); return s.getsockname()[1]
def start(tmp, *flags, port=None, path=None):
    port = port or free_port(); path = path or tempfile.mkdtemp(dir=tmp)
    p = subprocess.Popen([MONGOD, "--dbpath", path, "--port", str(port), "--bind_ip", "127.0.0.1", "--nounixsocket", "--wiredTigerCacheSizeGB", "0.25", *flags], stdout=open(path + ".log", "a"), stderr=subprocess.STDOUT)
    p.path = path; running.append(p)
    for _ in range(300):
        if p.poll() is not None: raise SystemExit(f"mongod ended with {p.poll()}:\n" + open(path + ".log").read()[-1500:])
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0: return p, port
        time.sleep(.1)
    raise SystemExit("mongod doesn't answer")
def stop(p): p.send_signal(signal.SIGINT); p.wait(30); running.remove(p)
def port_(url, steps, b=None, **more):
    job = dict(op="storage", kind="mongo", url=url, builder=b or dict(prefix="fsm", separator=":", with_destiny=True), steps=steps, **more)
    return subprocess.run([HOST], input=(json.dumps(job) + "\n").encode(), capture_output=True).stdout.decode()[:-1]
def check(what, ok, *info):
    global checks; checks += 1
    if not ok: wrong.append((what, *(str(i)[:1200] for i in info)))
# What a driver adds to the words of the server, and the moment and the process that the server itself names.
short = lambda out: SEP.join(p.split(", full error")[0].split(" (configured timeouts")[0] for p in out.split(SEP))

async def programs(tmp):
    p, port = start(tmp); db = pymongo.MongoClient("127.0.0.1", port); total = refused = documents = 0; bad = {"results": [], "documents": []}
    say = db.server_info()["version"]
    for i in range(N):
        cls = (PyMongoStorage, MongoStorage)[i % 2]; b = builder(); b["with_destiny"] |= R.random() < .8; steps = [s for s in program(R.randrange(1, 25)) if s["do"] != "close"]
        tail = R.choice(["", "", "/?w=majority", "/?w=2&wTimeoutMS=50", "/?w=1&journal=true"])
        if R.random() < .7:
            for s in steps:
                if "data" in s: s["data"] = {k.replace(".", "_").replace("$", "_").replace("\0", "") or "k": v for k, v in s["data"].items()}
        for name in ("python", "blood"): db[name]["c"].drop()
        st = cls.from_url(f"mongodb://127.0.0.1:{port}{tail}", key_builder=DefaultKeyBuilder(**b), db_name="python", collection_name="c")
        w = short(await perform(st, steps)).replace("\n", "\\n"); c = st.close()
        if asyncio.iscoroutine(c): await c
        g = port_(f"mongodb://127.0.0.1:{port}{tail}", steps, b, db="blood", collection="c")
        kept = [sorted(bson.encode(d) for d in db[name]["c"].find()) for name in ("python", "blood")]
        if os.environ.get("BREAK") and i in (1, 2): g, kept[0] = g + "#", kept[0] + [b"x"]
        total += len(steps); refused += sum(x.startswith("!") for x in w.split(SEP)); documents += len(kept[0])
        if w != g: bad["results"].append((steps, w, g))
        if kept[0] != kept[1]: bad["documents"].append((steps, *kept))
    print(f"mongod {say}: {N} programs, {total} steps ({refused} refused by the server or the driver), {documents} documents: " + ", ".join(f"{len(v)} differ in {k}" for k, v in bad.items()))
    for k, v in bad.items():
        check(k, not v, len(v), *(v[0] if v else ()))
    k = storage_key("default"); big = {"big": "жЯ😀x" * 200_000, "n": list(range(5000))}
    g = port_(f"mongodb://127.0.0.1:{port}", [dict(do="set_data", key=k, data=big), dict(do="get_data", key=k)]); check("2 MB of data", g == f"ok{SEP}{json.dumps(big)}", g[:300])
    st = PyMongoStorage.from_url(f"mongodb://127.0.0.1:{port}"); await st.set_data(StorageKey(1, 2, 3), {"from": "python", "n": 1.5}); await st.set_state(StorageKey(1, 2, 3), "S:a")
    g = port_(f"mongodb://127.0.0.1:{port}", [dict(do="get_state", key=dict(bot_id=1, chat_id=2, user_id=3, destiny="default")), dict(do="get_data", key=dict(bot_id=1, chat_id=2, user_id=3, destiny="default"))], dict(prefix="fsm", separator=":")); await st.close()
    check("the port reads what Python wrote", g == f'state S:a{SEP}{{"from": "python", "n": 1.5}}', g); stop(p)

ONCE = [dict(do="set_state", key=dict(bot_id=1, chat_id=2, user_id=3, destiny="default"), state="x"), dict(do="get_state", key=dict(bot_id=1, chat_id=2, user_id=3, destiny="default"))]; GOOD = f"ok{SEP}state x"
async def users(tmp):
    p, port = start(tmp); db = pymongo.MongoClient("127.0.0.1", port); names = [("u", "p", "admin", "SCRAM-SHA-256"), ("old", "p", "admin", "SCRAM-SHA-1")]
    db.admin.command("createUser", "root", pwd="root", roles=["root"])
    for i in range(12):
        name = "".join(R.choice("abcXYZ09%:@/ +&ж字é") for _ in range(R.randrange(1, 9))) + str(i); pw = "".join(R.choice("abcXYZ09%:@/ +&=,<>\"ж字é") for _ in range(R.randrange(1, 14)))
        names.append((name, pw, R.choice(["admin", "users"]), "SCRAM-SHA-256"))
    for name, pw, source, how in names: db[source].command("createUser", name, pwd=pw, roles=[dict(role="readWriteAnyDatabase", db="admin")] if source == "admin" else [dict(role="readWrite", db="aiogram_fsm")], mechanisms=[how])
    db.close(); stop(p); p, port = start(tmp, "--auth", path=p.path)
    for name, pw, source, how in names:
        url = lambda pw: f"mongodb://{quote_plus(name)}:{quote_plus(pw)}@127.0.0.1:{port}/?authSource={source}"
        st = PyMongoStorage.from_url(url(pw)); w = await perform(st, ONCE); await st.close(); g = port_(url(pw), ONCE)
        if how == "SCRAM-SHA-256": check("login", w == g == GOOD, name, pw, source, w, g)
        else: check("only SCRAM-SHA-1", w == GOOD and g.startswith("!"), g)  # a difference, see PARITY.md
        st = PyMongoStorage.from_url(url(pw + "x")); w = short(await perform(st, ONCE)); await st.close(); g = port_(url(pw + "x"), ONCE)
        if how == "SCRAM-SHA-256": check("wrong password", w == g and "Authentication failed" in g, w, g)
    st = PyMongoStorage.from_url(f"mongodb://127.0.0.1:{port}"); w = short(await perform(st, ONCE)); await st.close(); g = port_(f"mongodb://127.0.0.1:{port}", ONCE); check("no login", w == g and "requires authentication" in g, w, g); stop(p)

async def tls(tmp):
    ca = certificates(tmp); open(f"{tmp}/srv.pem", "w").write(open(f"{tmp}/srv.key").read() + open(f"{tmp}/srv.crt").read())
    p, port = start(tmp, "--tlsMode", "requireTLS", "--tlsCertificateKeyFile", f"{tmp}/srv.pem", "--tlsCAFile", f"{tmp}/ca.crt", "--tlsAllowConnectionsWithoutCertificates")
    for host in ("localhost", "127.0.0.1"): g = port_(f"mongodb://{host}:{port}/?tls=true&serverSelectionTimeoutMS=5000", ONCE, ca=ca); check(f"TLS to {host}", g == GOOD, g)
    g = port_(f"mongodb://localhost:{port}/?tls=true&serverSelectionTimeoutMS=100", ONCE[:1], ca=""); check("a certificate nobody vouches for", g.startswith("!ServerSelectionTimeoutError"), g)
    g = port_(f"mongodb://localhost:{port}/?serverSelectionTimeoutMS=100", ONCE[:1]); check("no TLS to a server that wants it", g.startswith("!"), g); stop(p)

async def elections(tmp):
    nodes = [start(tmp, "--replSet", "rs", "--oplogSize", "50") for _ in range(3)]; names = [f"127.0.0.1:{port}" for _, port in nodes]
    one = pymongo.MongoClient(names[0], directConnection=True); one.admin.command("replSetInitiate", dict(_id="rs", members=[dict(_id=i, host=n) for i, n in enumerate(names)], settings=dict(electionTimeoutMillis=1000)))
    rs = pymongo.MongoClient(f"mongodb://{','.join(names)}/?replicaSet=rs"); rs.db.c.insert_one({}); time.sleep(2)
    primary = lambda: "%s:%s" % rs.primary if rs.primary else None
    first = primary(); other = next(n for n in names if n != first)
    g = port_(f"mongodb://{other}/?replicaSet=rs", ONCE); check("finds the primary through a secondary", g == GOOD, g)
    g = port_(f"mongodb://{other}/?replicaSet=nope&serverSelectionTimeoutMS=300", ONCE); check("another replica set", "nope" in g and g.startswith("!"), g)
    steps = []; key = dict(bot_id=1, chat_id=2, user_id=3, destiny="default")
    for i in range(6000): steps += [dict(do="set_state", key=key, state=f"s{i}"), dict(do="get_state", key=key)]
    def trouble():
        time.sleep(1.5)
        try: rs.admin.command("replSetStepDown", 20, secondaryCatchUpPeriodSecs=5)
        except pymongo.errors.PyMongoError: pass
    t = threading.Thread(target=trouble); t.start(); began = time.time(); g = port_(f"mongodb://{','.join(names)}/?replicaSet=rs&w=majority", steps); took = time.time() - began; t.join(); got = g.split(SEP)
    for _ in range(50):
        try: rs.admin.command("ping"); break
        except pymongo.errors.PyMongoError: time.sleep(.2)
    lost = [(i, x) for i, x in enumerate(got) if x != ("ok" if i % 2 == 0 else f"state s{i // 2}")]
    print(f"replica set: {first} stepped down for {primary()} during {len(steps)} steps in {took:.1f} s; {len(lost)} steps failed: {lost[:3]}")
    check("another primary was elected meanwhile", took > 2 and primary() != first, took, first, primary()); check("no step is lost in an election", len(got) == len(steps) and not lost, len(got), lost[:3])
    # The primary dies without a word.
    dead = next(p for p, port in nodes if f"127.0.0.1:{port}" == primary()); was = primary()
    t = threading.Thread(target=lambda: (time.sleep(1.5), dead.kill())); t.start(); g = port_(f"mongodb://{','.join(names)}/?replicaSet=rs&w=majority", steps); t.join(); got = g.split(SEP); running.remove(dead)
    bad = [(i, x) for i, x in enumerate(got) if x != ("ok" if i % 2 == 0 else f"state s{i // 2}")]
    print(f"replica set: {was} was killed during {len(steps)} steps; {len(bad)} steps failed: {bad[:3]}"); check("goes on after the primary died", len(got) == len(steps) and got[-1] == "state s5999" and len(bad) <= 4, bad[:5])

async def main():
    tmp = tempfile.mkdtemp(prefix="diff_mongo")
    try:
        for part in (programs, users, tls, elections): await part(tmp)
    finally:
        for p in list(running): p.kill(); p.wait()
        shutil.rmtree(tmp, ignore_errors=True)
    for w in wrong: print("--", *w, sep="\n     ")
    print(f"{checks} checks, {len(wrong)} failed"); return bool(wrong)
if __name__ == "__main__": sys.exit(asyncio.run(main()))
