"""Differential test of scenes: random scene programs run through Python's Dispatcher and the port.

usage: tools/diff_scene.py [programs] [seed]     (needs target/diff_fsm: blood build diff_fsm -o target/diff_fsm)

A program is a set of scene classes (with bases, mixins, resolvers and settings), plain handlers, and
what every handler does when it runs. Compared after every event: which handlers, filters and actions
ran, in which order, what was in their data and which state they saw, the outcome, the state, the
data and the history. BREAK=1 spoils one expected answer, to see that the comparison can fail.
"""
import asyncio, json, os, random, subprocess, sys, types as pytypes, warnings
from collections import Counter
warnings.simplefilter("ignore")
import logging; logging.disable(logging.CRITICAL)
from aiogram import Bot, Dispatcher
from aiogram.dispatcher.event.bases import UNHANDLED, CancelHandler, SkipHandler
from aiogram.fsm.context import FSMContext
from aiogram.fsm.scene import After, HistoryManager, Scene, SceneAction, SceneRegistry, on
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Update
from aiogram.utils.class_attrs_resolver import get_reversed_mro_unique_attrs_resolver, get_sorted_mro_attrs_resolver, inspect_members_resolver

H = os.path.dirname(os.path.abspath(__file__))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
R = random.Random(SEED)
HOST = os.environ.get("DIFFHOST", os.path.join(H, "..", "target", "diff_fsm"))
SEP, FUEL = "\x1f", 12
TEXTS = ["a", "b", "ж", "*"]; EVENTS = ["message", "callback_query"]
RESOLVERS = {"sorted": get_sorted_mro_attrs_resolver, "reversed": get_reversed_mro_unique_attrs_resolver, "members": inspect_members_resolver}


def maybe(p, f): return f() if R.random() < p else None
def kwargs(): return {f"k{R.randrange(4)}": R.choice([1, "x", None, [1, "ж"], {"a": 2}]) for _ in range(R.choice([0, 0, 0, 1, 2]))}


def program():
    states = R.sample(["one", "two", "three", "it's", "ж"], R.randrange(1, 5)); scripts = {}
    def filters(): return [{"text": R.choice(TEXTS)} for _ in range(R.choice([0, 1, 1, 1, 2]))]
    def after(): return R.choice([{}, {}, {}, {"after": "exit"}, {"after": "back"}, {"after": "leave"}, {"after": "goto", "goto": R.choice(states + ["nowhere"] * (R.random() < .1))}])
    def steps(scene, action):
        out = []
        for _ in range(R.choice([0, 0, 1, 1, 2, 3] if not action else [0, 0, 0, 1, 1, 2])):
            do = R.choice((["goto", "goto", "back", "exit", "leave", "leave_quietly", "retake", "enter"] if scene else []) + ["scenes.enter", "scenes.close", "update", "update", "set_state"] + ["fail", "skip", "cancel", "unhandled"] * (R.random() < .2))
            s = {"do": do, "data": kwargs()}
            if do in ("goto", "scenes.enter"): s["to"] = R.choice(states + ["nowhere"] * (R.random() < .15) + [None] * (do == "scenes.enter" and R.random() < .2))
            if do == "set_state": s["to"] = R.choice(states + [None, "elsewhere"])
            if do == "update": s["data"] = {R.choice("abc"): R.randrange(9) for _ in range(R.randrange(1, 3))}
            if R.random() < .2: s["catch"] = True
            out.append(s)
        return out
    classes = []
    for i in range(len(states) + R.choice([0, 0, 1, 2])):
        # Some bases are plain classes: their handlers are inherited, they are no scenes themselves.
        mixin = R.random() < .2; name = f"C{i}"; attrs = []; bases = [c["name"] for c in classes if R.random() < .25 and (c["mixin"] or not mixin)]
        R.shuffle(bases)
        for attr in R.sample(["h1", "h2", "h3", "aa", "zz", "act"], R.randrange(6)):
            handler = f"{name}.{attr}"
            if R.random() < .15: attrs.append({"attr": attr, "bare": True, "event": R.choice(EVENTS), "filters": filters(), **(after() or {"after": "exit"}), "handler": ""}); attrs[-1].setdefault("after", "exit"); continue
            decorators, action = [], False
            for _ in range(R.choice([0, 1, 1, 1, 1, 2, 3])):
                act = R.choice(["", "", "enter", "enter", "leave", "exit", "back"]); action |= bool(act)
                decorators.append({"event": R.choice(EVENTS), "action": act, **({} if act else {"filters": filters(), **after()})})
            attrs.append({"attr": attr, "handler": handler, "on": decorators}); scripts[handler] = steps(True, action)
        classes.append({"name": name, "mixin": mixin, "bases": bases, "attrs": attrs, "state": states[i] if i < len(states) else None, "resolver": maybe(.3, lambda: R.choice(list(RESOLVERS))),
                        "reset_data": maybe(.3, lambda: R.random() < .7), "reset_history": maybe(.2, lambda: R.random() < .7), "without_state": maybe(.3, lambda: R.random() < .7)})
    registered = [c["name"] for c in classes[:len(states)] if not c["mixin"]]
    registered += [c["name"] for c in classes[len(states):] if not c["mixin"]][: R.randrange(2)]  # a scene for users without a state
    if not registered: return program()
    R.shuffle(registered)
    plain = []
    for i in range(R.randrange(1, 4)):
        h = {"handler": f"plain{i}", "filters": filters()}
        if R.random() < .4: h |= {"as_handler": kwargs(), "scene": R.choice([c["state"] for c in classes[:len(states)] if not c["mixin"]] or [None])}
        if h.get("scene", "") is None: h.pop("scene"); h.pop("as_handler")
        if "scene" in h: pass
        else: scripts[h["handler"]] = steps(False, False) or [{"do": "scenes.enter", "to": R.choice(states), "data": kwargs()}]
        plain.append(h)
    events = []
    for i in range(R.randrange(2, 9)):
        user = {"id": 1, "is_bot": False, "first_name": "A"}; t = R.choice(["a", "b", "ж", "other"])
        body = {"message": {"message_id": 1, "date": 1, "chat": {"id": 1, "type": "private"}, "from": user, "text": t}} if R.random() < .7 else \
               {"callback_query": {"id": "1", "from": user, "chat_instance": "1", "data": t, "message": {"message_id": 1, "date": 1, "chat": {"id": 1, "type": "private"}}}}
        events.append({"update": {"update_id": i + 1, **body}, "data": kwargs()})
    return {"op": "scene", "classes": classes, "registered": registered, "plain": plain, "scripts": scripts, "events": events, "fuel": FUEL, "start_state": R.choice([None, None, *states, "elsewhere"])}


compact = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
def problem(e): return f"{type(e).__name__}: {e}"


async def play(job, stats):
    lines, fuel = [], [0]; storage = MemoryStorage(); bot = Bot("42:TEST")
    shown = lambda kw: ",".join(f"{k}={compact(kw[k])}" for k in sorted(kw) if k.startswith("k"))
    def text_filter(spec):
        async def check(event, **kw):
            t = event.text if hasattr(event, "text") else event.data
            return {"kf": f"text {spec}"} if spec in ("*", t) else False
        return check
    filters = lambda d: [text_filter(f["text"]) for f in d.get("filters", [])]
    byname = {}
    def after(d):
        match d.get("after"):
            case "exit": return After.exit()
            case "back": return After.back()
            case "leave": return After(SceneAction.leave)
            case "goto": return After.goto(d["goto"])
    async def perform(name, wizard, kw):
        state, scenes = kw["state"], kw["scenes"]
        lines.append(f"{name}({shown(kw)}) in {await state.get_state()}"); stats[name.split(".")[0][:5]] += 1
        for s in job["scripts"].get(name, []):
            fuel[0] -= 1
            if fuel[0] < 0: break
            d = s["data"]; stats[s["do"]] += 1
            try:
                match s["do"]:
                    case "goto": await wizard.goto(s["to"], **d)
                    case "back": await wizard.back(**d)
                    case "exit": await wizard.exit(**d)
                    case "leave": await wizard.leave(**d)
                    case "leave_quietly": await wizard.leave(_with_history=False, **d)
                    case "retake": await wizard.retake(**d)
                    case "enter": await wizard.enter(**d)
                    case "scenes.enter": await scenes.enter(s["to"], **d)
                    case "scenes.close": await scenes.close(**d)
                    case "update": await state.update_data(d)
                    case "set_state": await state.set_state(s["to"])
                    case "fail": raise RuntimeError("boom")
                    case "skip": raise SkipHandler
                    case "cancel": raise CancelHandler
                    case "unhandled": return UNHANDLED
            except (SkipHandler, CancelHandler) as e:
                # In the port a handler returns these, so they can't be caught where they are raised.
                if s["do"] in ("skip", "cancel") or not s.get("catch"): raise
                lines.append(f"{name} caught {problem(e)}")
            except Exception as e:
                if not s.get("catch"): raise
                lines.append(f"{name} caught {problem(e)}")
        return name
    for c in job["classes"]:
        ns = {"__qualname__": c["name"]}
        for a in c["attrs"]:
            if a.get("bare"): ns[a["attr"]] = getattr(on, a["event"])(*filters(a), after=after(a)); continue
            def make(name):
                async def method(self, event, **kw): return await perform(name, self.wizard, kw)
                return method
            f = make(a["handler"])
            for d in a["on"]:
                marker = getattr(on, d["event"])
                f = (getattr(marker, d["action"])() if d["action"] else marker(*filters(d), after=after(d)))(f)
            ns[a["attr"]] = f
        opts = {"state": c["state"], "reset_data_on_enter": c["reset_data"], "reset_history_on_enter": c["reset_history"], "callback_query_without_state": c["without_state"],
                "attrs_resolver": RESOLVERS.get(c["resolver"])}
        bases = tuple(byname[b] for b in c["bases"])
        if c["mixin"]: opts = {}
        elif not any(issubclass(b, Scene) for b in bases): bases += (Scene,)
        byname[c["name"]] = pytypes.new_class(c["name"], bases, opts, lambda x, ns=ns: x.update(ns))
    dp = Dispatcher(storage=storage)
    async def adds(handler, event, data): data["k_outer"] = 1; return await handler(event, data)
    states = {c["state"]: byname[c["name"]] for c in job["classes"][::-1] if not c["mixin"]}
    for observer in (dp.message, dp.callback_query):
        observer.outer_middleware(adds)
        for h in job["plain"]:
            def make(name):
                async def handler(event, **kw): return await perform(name, None, kw)
                return handler
            observer.register(states[h["scene"]].as_handler(**h["as_handler"]) if "as_handler" in h else make(h["handler"]), *filters(h))
    registry = SceneRegistry(dp)
    for n in job["registered"]: registry.add(byname[n])
    for r in dp.sub_routers: lines.append("router " + r.name.replace("__main__.", "").replace(f"{byname[job['registered'][0]].__module__}.", ""))
    state = FSMContext(storage, StorageKey(42, 1, 1)); history = HistoryManager(state)
    if job["start_state"]: await state.set_state(job["start_state"])
    for e in job["events"]:
        fuel[0] = job["fuel"]
        try:
            r = await dp.feed_update(bot, Update.model_validate(e["update"]), **e["data"])
            lines.append("=> UNHANDLED" if r is UNHANDLED else f"=> {None if r is None else compact(r)}")
        except (SkipHandler, CancelHandler, Exception) as x: lines.append(f"=> {problem(x)}")
        records = "; ".join(f"{r.state}{json.dumps(r.data)}" for r in await history.all())
        lines.append(f"state={await state.get_state()} data={json.dumps(await state.get_data())} history=[{records}]")
        stats["history>1"] += len(await history.all()) > 1; stats["history=10"] += len(await history.all()) == 10
    await bot.session.close()
    return SEP.join(lines)


async def main():
    jobs, want, stats, refused = [], [], Counter(), 0
    for _ in range(N):
        j = program()
        try: w = await play(j, stats)
        except TypeError as e:
            w = f"!{problem(e)}"; refused += 1
        jobs.append(j); want.append(w.replace("\n", "\\n"))
    if os.environ.get("BREAK"): want[next(i for i, w in enumerate(want) if i > len(want) // 2 and not w.startswith("!"))] += "#"
    p = subprocess.run([HOST], input=("\n".join(map(json.dumps, jobs)) + "\n").encode(), capture_output=True, timeout=900)
    got = p.stdout.decode().split("\n")[:-1]
    if p.returncode or len(got) != len(jobs): print("exit", p.returncode, len(got), "answers for", len(jobs), p.stderr.decode()[-600:])
    both = lambda w, g: w == g or w.startswith("!TypeError: Cannot create a consistent") and g.startswith("!TypeError: Cannot create a consistent")
    bad = [(j, w, g) for j, w, g in zip(jobs, want, got + [""] * len(jobs)) if not both(w, g)]
    events = sum(len(j["events"]) for j in jobs)
    print(f"seed {SEED}: {len(jobs)} scene programs with {events} events, {len(jobs) - len(bad)} equal ({refused} impossible class hierarchies refused by both), {len(bad)} differ")
    print("  what ran:", ", ".join(f"{k} {v}" for k, v in sorted(stats.items(), key=lambda x: -x[1]) if not k.startswith("C")), "| handlers of scenes", sum(v for k, v in stats.items() if k.startswith("C")))
    bad.sort(key=lambda b: len(json.dumps(b[0])))
    for j, w, g in bad[: int(os.environ.get("SHOW", 2))]:
        a, b = w.split(SEP), g.split(SEP); i = next((i for i, (x, y) in enumerate(zip(a + [""], b + [""])) if x != y), 0)
        print("  job ", json.dumps(j, ensure_ascii=False)[:3000]); print("   same ", *a[max(0, i - 4):i], sep="\n      "); print("   want ", *a[i:i + 3], sep="\n      "); print("   got  ", *b[i:i + 3], sep="\n      ")
    sys.exit(bool(bad))


if __name__ == "__main__": asyncio.run(main())
