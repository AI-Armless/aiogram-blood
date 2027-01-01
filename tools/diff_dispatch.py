"""Differential test of the dispatcher: random router trees run by Python aiogram and by the port.

Every handler, filter and middleware does what the case tells it and logs what it sees (data, router,
handler, state, event context, exception). The logs, with the framework's own records in between, and
the result must be equal.

    python tools/diff_dispatch.py [CASES] [SEED]        HOST: diff_dispatch/target or $DIFF_DISPATCH
    BREAK=1: for the port only, every handler that skips returns UNHANDLED instead, and every ValueError is a
    RuntimeError, to see the test fail
"""
import asyncio, collections, copy, json, logging, os, random, re, subprocess, sys, warnings
from contextlib import asynccontextmanager
from typing import Any
from aiogram import Bot, Dispatcher, Router
from aiogram.dispatcher.event.bases import REJECTED, UNHANDLED, CancelHandler, SkipHandler
from aiogram.dispatcher.middlewares.user_context import UserContextMiddleware
from aiogram import F
from aiogram.dispatcher.event.telegram import TelegramEventObserver
from aiogram.filters import ExceptionTypeFilter, Filter, MagicData, and_f, invert_f, or_f
from aiogram.fsm.storage.base import BaseEventIsolation, BaseStorage
from aiogram.fsm.strategy import FSMStrategy
from aiogram.methods import SendMessage, TelegramMethod
from aiogram.types import ErrorEvent, Update
from aiogram.webhook.security import IPFilter

H = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = random.Random(SEED)
# the random object maker of diff_api.py
OBJ: dict[str, Any] = {"__file__": os.path.join(H, "diff_api.py"), "__name__": "diff_api"}
exec(open(OBJ["__file__"]).read().split("\njobs, want")[0].replace("sys.argv", "[0]"), OBJ)
OBJ["R"] = R

# ---------------------------------------------------------------- the case, run by Python

BUILTIN = {"dispatcher", "bot", "bots", "router", "event_update", "event_router", "handler", "event_context", "event_from_user",
           "event_chat", "event_thread_id", "fsm_storage", "state", "raw_state", "self"}
LOG: list[str] = []
note = LOG.append


class Records(logging.Handler):
    def emit(self, r):
        level = {"WARNING": "warn"}.get(r.levelname, r.levelname.lower())
        LOG.append(f"{level} {r.name}: {r.getMessage()}")


def js(v): return json.dumps(v, ensure_ascii=False, separators=(",", ":"))
def sorted_json(m): return ",".join(f"{k}={js(m[k])}" for k in sorted(m))
def key_text(k): return f"{k.bot_id}:{k.chat_id}:{k.user_id}:{k.thread_id}:{k.business_connection_id}:{k.destiny}:{str(k.is_guest).lower()}"


def context_text(e):
    if e is None: return "None/None/None/None/false/None"
    return f"{e.chat_id}/{e.user_id}/{e.thread_id}/{e.business_connection_id}/{str(e.is_guest).lower()}/{e.sender_chat.id if e.sender_chat else None}"


def seen(event_type, event, data):
    h = data.get("handler")
    handler = "None"
    if h is not None:
        handler = f"{getattr(h.callback, 'case_name', None) or 'Dispatcher.' + h.callback.__name__}{{{sorted_json(h.flags)}}}"
    router = data["event_router"].name if "event_router" in data else ""
    state = key_text(data["state"].key) if data.get("state") else "None"
    error = f"{type(event.exception).__name__}: {event.exception}" if isinstance(event, ErrorEvent) else "None"
    user = {k: v for k, v in data.items() if k not in BUILTIN}
    return f"{event_type} [{sorted_json(user)}] router={router} handler={handler} state={state} raw={data.get('raw_state')} ctx={context_text(data.get('event_context'))} error={error}"


def shown(r):
    if r is None: return "done"
    if r is UNHANDLED: return "unhandled"
    if r is REJECTED: return "rejected"
    if isinstance(r, Exception): return f"raise {type(r).__name__}: {r}"
    if isinstance(r, TelegramMethod): return f"reply {r.__api_method__}"
    return f"value {js(r)}"


def produce(out, name):
    if out == "done": return None
    if out == "value": return name
    if out == "reply": return SendMessage(chat_id=1, text=name)
    if out == "unhandled": return UNHANDLED
    if out == "rejected": return REJECTED
    if out == "skip": raise SkipHandler
    if out == "cancel": raise CancelHandler
    if out == "fail_skip": raise SkipHandler(name)
    if out == "fail_cancel": raise CancelHandler(name)
    if out == "value_error": raise ValueError(f"bad {name}")
    raise RuntimeError(f"boom {name}")


def change(a, data):
    data.update(a.get("add", {}))
    for k in a.get("drop", []): data.pop(k, None)
    if a.get("raw_state") is not None: data["raw_state"] = a["raw_state"]


class Table(BaseStorage):
    def __init__(self, act): self.act = act
    async def get_state(self, key):
        note(f"get_state {key_text(key)}")
        if self.act.get("do") == "raise": raise RuntimeError("boom storage")
        return self.act.get("raw_state")
    async def set_state(self, key, state=None): ...
    async def set_data(self, key, data): ...
    async def get_data(self, key): return {}
    async def close(self): note("storage closed")


class Locks(BaseEventIsolation):
    def __init__(self, act): self.act = act
    @asynccontextmanager
    async def lock(self, key):
        note(f"lock {key_text(key)}")
        if self.act.get("do") == "raise": raise RuntimeError("boom isolation")
        try: yield
        finally: note(f"unlock {key_text(key)}")
    async def close(self): note("isolation closed")


class Tree:
    def __init__(self, case): self.c, self.acts = case, case.get("acts", {})

    def handler(self, name, event_type):
        async def handler(event, **data):
            note(f"handler {name} {seen(event_type, event, data)}")
            return produce(self.acts[name]["out"], name)
        handler.case_name = name
        return handler

    def filter(self, spec, event_type):
        if spec["kind"] == "and": return and_f(*(self.filter(x, event_type) for x in spec["of"]))
        if spec["kind"] == "or": return or_f(*(self.filter(x, event_type) for x in spec["of"]))
        if spec["kind"] == "not": return invert_f(self.filter(spec["of"][0], event_type))
        name = spec["name"]
        if spec["kind"] == "data":
            f = F
            for n in name.split("."): f = f.attr_(n)
            return MagicData(f == spec["value"])
        if spec["kind"] == "error": return ExceptionTypeFilter(CLASSES[name])
        a = self.acts[name]
        class Custom(Filter):
            async def __call__(self, event, **data):
                note(f"filter {name} {seen(event_type, event, data)}")
                do = a.get("do")
                if do == "raise": produce(a["out"], name)
                if do == "fail": return False
                if do == "has": return a["key"] in data
                if do == "raw_state": return data.get("raw_state") == a["key"]
                added = dict(a.get("add", {}))
                if a.get("raw_state") is not None: added["raw_state"] = a["raw_state"]
                return added or True
        return Custom()

    def middleware(self, name, event_type):
        a = self.acts[name]; do = a.get("do")
        async def call(handler, event, data):
            try: return await handler(event, data)
            except Exception as e: return e
        async def middleware(handler, event, data):
            note(f"+{name} {seen(event_type, event, data)}")
            if do == "stop": return produce(a["out"], name)
            change(a, data)
            if do == "raise_before": return produce(a["out"], name)
            result = await call(handler, event, {**data, f"own_{name}": True} if do == "new_data" else data)
            if do == "twice":
                note(f"={name} {shown(result)} {seen(event_type, event, data)}")
                if not isinstance(result, Exception): result = await call(handler, event, data)
            note(f"-{name} {shown(result)} {seen(event_type, event, data)}")
            failed = isinstance(result, Exception)
            if do == "swallow" and failed: return produce(a["out"], name)
            if failed: raise result
            if do in ("raise_after", "override"): return produce(a["out"], name)
            return result
        return middleware

    def observer(self, spec, o, event_type):
        for f in spec.get("filters", []): o.filter(self.filter(f, event_type))
        for m in spec.get("outer", []): o.outer_middleware(self.middleware(m, event_type))
        for m in spec.get("inner", []): o.middleware(self.middleware(m, event_type))
        for h in spec.get("handlers", []):
            o.register(self.handler(h["name"], event_type), *(self.filter(f, event_type) for f in h.get("filters", [])), flags=dict(h.get("flags", {})))

    def callback(self, name):
        async def callback(bot, router, bots=(0,), **data):
            user = {k: v for k, v in data.items() if k not in BUILTIN}
            note(f"callback {name} [{sorted_json(user)}] router={router.name} bot={bot.id} bots={len(bots)}")
            if self.acts[name]["out"] == "boom": raise RuntimeError(f"boom {name}")
        return callback

    def fill(self, spec, r):
        for event, s in spec.get("observers", {}).items():
            if event not in r.observers: r.observers[event] = TelegramEventObserver(router=r, event_name=event)
            self.observer(s, r.observers[event], event)
        for n in spec.get("startup", []): r.startup.register(self.callback(n))
        for n in spec.get("shutdown", []): r.shutdown.register(self.callback(n))
        for child in spec.get("children", []):
            below = Router(name=child["name"]); self.fill(child, below); r.include_router(below)


async def run_python(c, bot):
    LOG.clear()
    tree = Tree(c)
    dp = Dispatcher(name=c["router"]["name"], storage=Table(c["storage"]), events_isolation=Locks(c["isolation"]),
                    fsm_strategy=FSMStrategy[c["strategy"]], fsm_key_on_sender_chat=c["key_on_sender_chat"], disable_fsm=c["disable_fsm"], **c["data"])
    tree.fill(c["router"], dp); tree.observer(c["update_observer"], dp.update, "update")
    op = c["op"]
    if op in ("feed", "feed_raw"):
        raw = json.loads(c["update"])
        try:
            if op == "feed": r = await dp.feed_update(bot, Update.model_validate(raw, context={"bot": bot}), **c["kwargs"])
            else: r = await dp.feed_raw_update(bot, raw, **c["kwargs"])
        except Exception as e: r = e
        note(f"result {shown(r)}")
    elif op == "custom":
        try: r = await dp.propagate_event(update_type=c["event_type"], event=c["event"], **{**c["kwargs"], "bot": bot})
        except Exception as e: r = e
        note(f"result {shown(r)}")
    elif op in ("startup", "shutdown"):
        try:
            if op == "startup": await dp.emit_startup(bot=bot, bots=[bot, bot], **{**c["data"], **c["kwargs"]})
            else: await dp.emit_shutdown(bot=bot, **{**c["data"], **c["kwargs"]})
            note("result ok")
        except Exception as e: note(f"result raise {type(e).__name__}: {e}")
    elif op == "context":
        e = UserContextMiddleware.resolve_event_context(Update.model_validate(json.loads(c["update"])))
        note(context_text(e))
        for o in (e.user, e.chat): note("None" if o is None else js(json.loads(json.dumps(o.model_dump(by_alias=True, warnings=False, exclude_none=True), default=lambda d: round(d.timestamp())))))
        state = dp.fsm.resolve_event_context(bot, {"event_context": e})
        note(key_text(state.key) if state else "None")
    elif op == "ip":
        f = IPFilter.default()
        for ip in c["allow"]:
            try: f.allow_ip(ip); note("allow true")
            except ValueError: note("allow false")
        for ip in c["ask"]:
            try: note(f"check {str(f.check(ip)).lower()}")
            except ValueError: note("check error")
    else:
        note(" ".join(dp.resolve_used_update_types(set(c["skip_events"]))))
    return list(LOG)


# ---------------------------------------------------------------- random cases

CLASSES = {"Exception": Exception, "RuntimeError": RuntimeError, "ValueError": ValueError, "LookupError": LookupError, "SkipHandler": SkipHandler}


class Maker:
    def __init__(self, calm, name="r0"): self.acts, self.n, self.calm, self.root = {}, 0, calm, name  # calm: how seldom something odd happens
    def name(self, prefix): self.n += 1; return f"{prefix}{self.n}"
    def data(self, p=.5): return {f"k{R.randrange(6)}": R.randrange(100) for _ in range(R.randrange(1, 3))} if R.random() < p else {}
    def raw(self): return {"raw_state": R.choice(["A:x", "B:y"])} if R.random() < .1 else {}

    def filter(self, depth=0, error=False):
        x = R.random()
        if depth < 2 and x < .2:
            kind = R.choice(["and", "or", "not"])
            return {"kind": kind, "of": [self.filter(depth + 1, error) for _ in range(1 if kind == "not" else R.randrange(1, 4))]}
        if x > .93:  # what the dispatcher puts into the data
            path, values = R.choice([("dispatcher.name", ["r0", "r1"]), ("event_router.name", ["r0", "r1", "r2"]), ("state.key.user_id", [5, 1087968824, None]), ("state.key.chat_id", [5, -100]), ("raw_state", ["A:x", None]),
                                     ("bot.id", [42, 43]), ("dispatcher.workflow_data.k1", [1]), ("bots", [None]), ("event_context.chat_id", [5, -100]), ("handler.flags.f", [1, 2, 3]), ("handler.flags", [{}, {"f": 1}, {"f": 2}])])
            return {"kind": "data", "name": path, "value": R.choice(values)}
        if error and x > .6: return {"kind": "error", "name": R.choice(list(CLASSES))}
        name = self.name("f"); do = R.choices(["pass", "fail", "raise", "has", "raw_state"], [6 * self.calm, 2, .25, 1.5, .5])[0]
        a = {"do": do, **({"add": self.data(), **self.raw()} if do in ("pass", "fail") else {})}
        if do == "raise": a["out"] = R.choice(["boom", "boom", "value_error", "fail_skip", "fail_cancel", "skip"])
        if do == "has": a["key"] = f"k{R.randrange(6)}"
        if do == "raw_state": a["key"] = R.choice(["A:x", "B:y"])
        self.acts[name] = a
        return {"kind": "custom", "name": name}

    def filters(self, p, error=False): return [self.filter(0, error) for _ in range(R.randrange(1, 4))] if R.random() < p else []

    def middleware(self):
        name = self.name("m")
        do = R.choices(["next", "stop", "raise_before", "raise_after", "swallow", "override", "twice", "new_data"], [9 * self.calm, .5, .4, .4, 1, .6, .6, 1.2])[0]
        out = R.choice(["boom", "skip", "cancel", "fail_skip", "fail_cancel", "value_error"] if do.startswith("raise") else ["done", "value", "unhandled", "rejected", "reply"] + (["boom", "skip", "fail_skip"] if do == "stop" else []))
        self.acts[name] = {"do": do, "out": out, "add": self.data(.7), "drop": [f"k{R.randrange(6)}"] if R.random() < .2 else [], **self.raw()}
        return name
    def middlewares(self, p): return [self.middleware() for _ in range(R.randrange(1, 4))] if R.random() < p else []

    def handler(self, p, error=False):
        name = self.name("h")
        self.acts[name] = {"out": R.choices(["done", "value", "reply", "unhandled", "rejected", "boom", "skip", "cancel", "fail_skip", "fail_cancel", "value_error"], [4, 1, 1, 2, .7, 1.2, 2, .2, 1, .2, 1])[0]}
        return {"name": name, "filters": self.filters(p, error), **({"flags": {"f": R.randrange(9)}} if R.random() < .2 else {})}

    def observer(self, filters=.25, error=False):
        return {"filters": self.filters(filters, error), "outer": self.middlewares(.4), "inner": self.middlewares(.4), "handlers": [self.handler(.6, error) for _ in range(R.randrange(0, 4))]}

    def callbacks(self):
        names = [self.name("c") for _ in range(R.randrange(0, 3))]
        for n in names: self.acts[n] = {"out": R.choices(["done", "boom"], [9, 1])[0]}
        return names

    def router(self, events, depth=0):
        return {"name": self.name("r"), "observers": {e: self.observer(error=e == "error") for e in events if R.random() < .85}, "startup": self.callbacks(), "shutdown": self.callbacks(),
                "children": [self.router(events, depth + 1) for _ in range(R.choice([0, 1, 2, 3]))] if depth < 3 and R.random() < .75 else []}


USERS = [{"id": 5, "is_bot": False, "first_name": "Женя 😀"}, {"id": 1087968824, "is_bot": True, "first_name": "Group"}]


def message():
    kind = R.choice(["private", "group", "supergroup", "channel"])
    m = {"message_id": 1, "date": 1, "chat": {"id": 5 if kind == "private" else -100, "type": kind}, "text": R.choice(["a", "привет", "😀"])}
    if R.random() < .85: m["from"] = R.choice(USERS)
    if R.random() < .3: m["sender_chat"] = {"id": R.choice([-100, -200]), "type": R.choice(["channel", "supergroup"])}
    if R.random() < .4: m["message_thread_id"] = R.choice([1, 77]); m["is_topic_message"] = R.choice([True, False])
    return m


def small_update():
    kind = R.choices(["message", "edited_message", "callback_query", "poll", "unknown"], [5, 1, 1, 1, .4])[0]
    u: dict[str, Any] = {"update_id": R.randrange(1000)}
    if kind in ("message", "edited_message"): u[kind] = message()
    if kind == "callback_query": u[kind] = {"id": "1", "from": USERS[0], "chat_instance": "c", "data": "d", **({"message": message()} if R.random() < .7 else {})}
    if kind == "poll": u[kind] = {"id": "1", "question": "q", "options": [], "total_voter_count": 0, "is_closed": False, "is_anonymous": True, "type": "regular", "allows_multiple_answers": False, "allows_revoting": False, "members_only": False}
    if kind == "unknown" and R.random() < .5: u["brand_new_event"] = {"id": 1}
    return u


def broken_update():
    u = small_update(); how = R.randrange(7)
    if how == 0: u["message"] = {"message_id": "x"}
    elif how == 1: u["message"] = 5; u["update_id"] = R.choice([7, "7x", None, True, 1.5])
    elif how == 2: del u["update_id"]; u["message"] = message()
    elif how == 3: u["message"] = {**message(), "chat": {"id": 1}}
    elif how == 4: u["callback_query"] = {"id": 1, "from": {"id": "x", "is_bot": "maybe"}, "message": R.choice([5, {"date": 0}, {"date": 1}])}
    elif how == 5:  # what pydantic converts
        u = {"update_id": R.choice([str(u["update_id"]), float(u["update_id"]), u["update_id"]]), "message": {**message(), "message_id": "1", "date": R.choice([1.5, "2", "2020-01-01T00:00:00Z"])}}
    else: u["message"] = {**message(), "photo": [{"file_id": "a"}, 5], "forward_origin": R.choice([{"type": "x"}, {}, 5, {"type": "user"}]), "entities": {}}
    return u


def address(near=None):
    if near and R.random() < .6: n = (near + R.choice([-2, -1, 0, 1, 2, 255, 256, 4095, 4096])) % 2**32
    else: n = R.choice([R.randrange(2**32), 0, 2**32 - 1, 2507710464 + R.choice([0, 1, 4094, 4095, 4096]), 1533805568 + R.choice([0, 1, 1022, 1023, 1024])])
    s = ".".join(str(n >> k & 255) for k in (24, 16, 8, 0))
    if R.random() < .12: s = R.choice([s + ".1", s[:-1], "0" + s, s + " ", "", "x", s.replace(".", ",", 1), s.replace(".", ".0", 1), "256" + s[s.index("."):], "::1", "\u0661" + s, s + "/", "1" * 12])
    return n, s


def network():
    n, s = address(); bits = R.choice([0, 8, 20, 24, 29, 30, 31, 32, R.randrange(20, 33)])
    if bits < 20 and R.random() < .9: bits = 24  # Python lists every host
    if R.random() < .8: s = ".".join(str((n >> (32 - bits) << (32 - bits)) >> k & 255) for k in (24, 16, 8, 0))
    mask = R.choice([str(bits)] * 4 + [".".join(str((2**32 - 2**(32 - bits)) >> k & 255) for k in (24, 16, 8, 0)), ".".join(str((2**(32 - bits) - 1) >> k & 255) for k in (24, 16, 8, 0)), "33", "", "x", "255.0.255.0", "0" + str(bits), " 24", "-1"])
    return n, f"{s}/{mask}" if mask not in ("0", "00", "0.0.0.0", "255.255.255.255") else f"{s}/32"


def make_case():
    op = R.choices(["feed", "feed_raw", "startup", "shutdown", "context", "types", "ip", "custom"], [12, 5, .7, .7, 3, .4, 2, 2])[0]
    m = Maker(R.choice([.6, 1, 2, 5]))
    c = {"op": op, "strategy": R.choice([s.name for s in FSMStrategy]), "key_on_sender_chat": R.random() < .5, "disable_fsm": R.random() < .15,
         "data": m.data(.6), "kwargs": m.data(.4), "storage": {"do": "raise" if R.random() < .04 else "", **({"raw_state": "A:x"} if R.random() < .5 else {})},
         "isolation": {"do": "raise" if R.random() < .04 else ""}, "skip_events": R.sample(["message", "poll", "error", "x"], R.randrange(0, 3)), "update_observer": {}, "router": {"name": "r0"}}
    if op == "ip":
        allowed = [R.choice([address, network])() for _ in range(R.randrange(0, 4))]
        c["allow"] = [s for _, s in allowed]; c["ask"] = [address(R.choice(allowed)[0] if allowed else None)[1] for _ in range(8)]
        u = {"update_id": 1}
    elif op == "context":
        fields = OBJ["TY"]["Update"]["fields"][1:]
        u = {"update_id": 1}
        for f in R.sample(fields, R.choice([1, 1, 1, 2, 0])): u[f["wire"]] = OBJ["val"](f["t"], 0, R.choice([.3, .6, 1]))
    else:
        own = ["own-event", "привет"] if op in ("custom", "types") else []
        c["router"] = m.router(["message", "edited_message", "callback_query", "poll", "error"][:0 if op == "custom" else 5] + own)
        if op == "custom": c |= {"event_type": R.choice(own * 3 + ["unheard of"]), "event": R.choice(["x", 5, {"id": 1}, [1]])}
        if R.random() < .5:
            c["update_observer"] = m.observer(.15)
            if R.random() < .5: c["update_observer"]["filters"] = []
        u = broken_update() if op == "feed_raw" and R.random() < .4 else small_update()
    c["acts"] = m.acts; c["update"] = json.dumps(u, ensure_ascii=R.random() < .5)
    return c


# ---------------------------------------------------------------- comparison

def tidy(line):
    line = re.sub(r"Duration \d+ ms", "Duration 0 ms", line)
    line = re.sub(r"(Unknown update type|Skipped update): .*", r"\1", line, flags=re.S)
    line = re.sub(r"(Error handler failed for skipped update[^\n]*)\n.*", r"\1", line, flags=re.S)
    return line.replace("result raise None", "result raise ")


def same(a, b):
    if a == b: return True
    try: return OBJ_num(json.loads(a)) == OBJ_num(json.loads(b))
    except Exception: return False


def OBJ_num(v):
    if isinstance(v, dict): return {k: OBJ_num(x) for k, x in v.items() if x is not None}
    if isinstance(v, list): return [OBJ_num(x) for x in v]
    return float(v) if isinstance(v, int) and not isinstance(v, bool) else v


def equal(w, g): return len(w) == len(g) and all(same(a, b) for a, b in zip(w, g))


def ask_port(cases):
    exe = os.environ.get("DIFF_DISPATCH", os.path.join(H, "..", "target", "diff_dispatch"))
    p = subprocess.run([exe], input="\n".join(json.dumps(c) for c in cases) + "\n", capture_output=True, text=True)
    if p.returncode: print("exit", p.returncode, p.stderr[-3000:])
    out = []
    for line in p.stdout.split("\n")[:-1]:
        try: out.append([tidy(x) for x in json.loads(line)])
        except ValueError: out.append([line])
    return out


async def main():
    root = logging.getLogger("aiogram"); root.setLevel(logging.DEBUG); root.handlers = [Records()]; root.propagate = False
    warnings.simplefilter("always")
    def warned(m, *a, **k):  # once, as Python's default filter does; here per dispatcher, that is per case
        line = f"warn aiogram.dispatcher: {m}"
        if line not in LOG: LOG.append(line)
    warnings.showwarning = warned
    bot = Bot("42:TEST")
    cases, want, skipped = [], [], 0
    while len(cases) < N:
        c = make_case()
        try: w = await run_python(c, bot)
        except Exception as e:
            if c["op"] == "context": skipped += 1; continue  # a random object Python refuses
            raise
        cases.append(c); want.append([tidy(x) for x in w])
    sent = copy.deepcopy(cases)
    if os.environ.get("BREAK"):
        for c in sent:
            for a in c["acts"].values():
                if a.get("out") == "skip": a["out"] = "unhandled"
                if a.get("out") == "value_error": a["out"] = "boom"
    got = ask_port(sent)
    bad = [i for i in range(N) if i >= len(got) or not equal(want[i], got[i])]
    ops = collections.Counter(c["op"] for c in cases); results = collections.Counter(re.sub(r"\d+", "", w[-1].split(" \"")[0]) for c, w in zip(cases, want) if c["op"].startswith("feed") or c["op"] == "custom")
    steps = collections.Counter(re.match(r"(handler|filter|[+=-]m|callback|get_state|lock|unlock|error|warn|info|debug)?", x)[0] for w in want for x in w)
    print(f"seed {SEED}: {N} cases {dict(ops)}, {sum(map(len, want))} trace lines, {N - len(bad)} equal, {len(bad)} differ; answered {len(got)}")
    print("  steps", dict(steps)); print("  results", dict(results.most_common(12)))
    for i in sorted(bad, key=lambda i: len(json.dumps(cases[i])))[:int(os.environ.get("SHOW", 2))]:
        print("-- case", i, json.dumps(cases[i], ensure_ascii=False)[:3000])
        g = got[i] if i < len(got) else []
        for k in range(max(len(want[i]), len(g))):
            a, b = (x[k] if k < len(x) else "<end>" for x in (want[i], g))
            if same(a, b): print("    ", a[:300])
            else: print("  python", a[:600]); print("  port  ", b[:600]); break
    return bool(bad)


sys.exit(asyncio.run(main()))
