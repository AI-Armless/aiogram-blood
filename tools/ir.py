"""Introspect the installed Python aiogram and build a language-neutral IR (JSON).

The source of truth is the live pydantic models, not the raw Bot API schema: this way the
port has exactly the fields, aliases, defaults and unions that aiogram exposes.
"""
import datetime, enum, glob, inspect, json, os, re, sys, types as pytypes, typing
import aiogram, aiogram.types as T, aiogram.methods as M, aiogram.enums as E
from aiogram.client.default import Default
from aiogram.types.base import TelegramObject, MutableTelegramObject
from aiogram.types import InputFile
from pydantic_core import PydanticUndefined

TYPES = [c for c in vars(T).values() if inspect.isclass(c) and issubclass(c, TelegramObject)]
TYPES = [c for c in dict.fromkeys(TYPES) if c not in (TelegramObject, MutableTelegramObject)
         and c.__name__ != "ErrorEvent"]  # ErrorEvent is a framework object, ported by hand
METHODS = [c for c in vars(M).values() if inspect.isclass(c) and issubclass(c, M.TelegramMethod)]
METHODS = [c for c in dict.fromkeys(METHODS) if c is not M.TelegramMethod]

def strip(a):
    while typing.get_origin(a) is typing.Annotated:
        a = typing.get_args(a)[0]
    return a

def alias_of(a):
    return getattr(a, "__name__", None) if isinstance(a, getattr(typing, "TypeAliasType", ())) or type(a).__name__ == "TypeAliasType" else None

def members(a):
    a = strip(a)
    if alias_of(a): return [("alias", alias_of(a))]
    o = typing.get_origin(a)
    if o in (typing.Union, pytypes.UnionType):
        out = []
        for x in typing.get_args(a): out += members(x)
        return out
    return [a]

def key(ms): return frozenset(m if isinstance(m, tuple) else (getattr(m, "__qualname__", None) or str(m)) for m in ms)

UNIONS, BYKEY = {}, {}
for f in sorted(glob.glob(os.path.join(os.path.dirname(T.__file__), "*_union.py"))):
    mod = sys.modules["aiogram.types." + os.path.basename(f)[:-3]]
    for n, v in vars(mod).items():
        if not n.endswith("Union") or n == "Union": continue
        if f.endswith("/" + re.sub(r"(?<!^)(?=[A-Z])", "_", n).lower() + ".py"):
            a = v.__value__ if alias_of(v) else v
            disc = None
            for md in getattr(a, "__metadata__", ()):
                d = getattr(md, "discriminator", None)
                disc = d if isinstance(d, str) else ("callable" if d else None) or disc
            UNIONS[n] = {"name": n, "members": members(a), "disc": disc}
            BYKEY.setdefault(key(members(a)), n)

missing = {}
def conv(a, where):
    a = strip(a)
    if alias_of(a): return {"k": "union", "n": alias_of(a)}
    if isinstance(a, str) and a.endswith("Union"): return {"k": "union", "n": a}  # recursive forward reference
    if a is type(None): return {"k": "none"}
    if a is bool: return {"k": "bool"}
    if a is int: return {"k": "i64"}
    if a is float: return {"k": "f64"}
    if a is str: return {"k": "str"}
    if a is datetime.datetime: return {"k": "datetime"}
    if a is InputFile: return {"k": "inputfile"}
    if a is typing.Any: return {"k": "any"}
    if inspect.isclass(a) and issubclass(a, enum.Enum): return {"k": "str" if issubclass(a, str) else "i64"}
    if inspect.isclass(a) and issubclass(a, TelegramObject): return {"k": "obj", "n": a.__name__}
    o = typing.get_origin(a)
    if o is typing.Literal:
        v = typing.get_args(a)[0]
        v = v.value if isinstance(v, enum.Enum) else v
        kind = "bool" if isinstance(v, bool) else "i64" if isinstance(v, int) else "str"
        return {"k": kind, "lit": v}
    if o is list: return {"k": "list", "of": conv(typing.get_args(a)[0], where)}
    if o is dict: return {"k": "any"}
    if o in (typing.Union, pytypes.UnionType):
        ms = members(a)
        opt = type(None) in ms; ms = [m for m in ms if m is not type(None)]
        dfl = Default in ms; ms = [m for m in ms if m is not Default]
        if len(ms) == 1:
            m = ms[0]
            inner = {"k": "union", "n": m[1]} if isinstance(m, tuple) else conv(m, where)
        else:
            n = BYKEY.get(key(ms))
            if not n:
                missing.setdefault(key(ms), (ms, []))[1].append(where)
                n = "?" + "|".join(sorted(map(str, key(ms))))
            inner = {"k": "union", "n": n}
        if dfl: return {"k": "def", "of": inner, "opt": opt}
        return {"k": "opt", "of": inner} if opt else inner
    raise TypeError(f"{where}: {a!r}")

def fields(c):
    out = []
    hints = typing.get_type_hints(c, include_extras=True) if False else None
    for n, f in c.model_fields.items():
        ann = f.annotation
        t = conv(ann, f"{c.__name__}.{n}")
        d = None
        if not f.is_required():
            v = f.get_default(call_default_factory=True)
            if isinstance(v, Default): d = {"default": v.name}
            elif isinstance(v, enum.Enum): d = {"v": v.value}
            else: d = {"v": v}
        out.append({"name": n, "wire": f.alias or n, "t": t, "d": d})
    return out

def fdocs(c):
    """Attribute docstrings (string literal right after an annotated assignment)."""
    import ast, textwrap
    try: tree = ast.parse(textwrap.dedent(inspect.getsource(c))).body[0]
    except Exception: return {}
    out, prev = {}, None
    for s in tree.body:
        if isinstance(s, ast.AnnAssign) and isinstance(s.target, ast.Name): prev = s.target.id
        elif prev and isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant) and isinstance(s.value.value, str):
            out[prev] = inspect.cleandoc(s.value.value); prev = None
        else: prev = None
    return out

def doc(c): return inspect.cleandoc(c.__doc__ or "")

def model(c):
    d = {}
    for b in reversed(c.__mro__):
        if b.__module__.startswith("aiogram."): d.update(fdocs(b))
    fs = fields(c)
    for f in fs: f["doc"] = d.get(f["name"], "")
    return {"name": c.__name__, "doc": doc(c), "fields": fs,
            "bases": [b.__name__ for b in c.__mro__[1:] if b.__module__.startswith("aiogram.types") and issubclass(b, TelegramObject)],
            "module": c.__module__}

def mem(m):
    if isinstance(m, tuple): return {"k": "union", "n": m[1]}
    return conv(m, "union") if m is not datetime.timedelta else {"k": "timedelta"}

ir = {"version": aiogram.__version__, "api_version": aiogram.__api_version__, "types": [model(c) for c in TYPES], "methods": [], "unions": [], "enums": []}
for c in METHODS:
    m = model(c); m["api"] = c.__api_method__; m["returns"] = conv(c.__returning__, c.__name__ + ".returns"); ir["methods"].append(m)
for n, u in UNIONS.items():
    ms = [x for x in u["members"] if x is not type(None)]
    ir["unions"].append({"name": n, "disc": u["disc"], "members": [mem(x) for x in ms]})
for n in E.__all__:
    c = getattr(E, n)
    ir["enums"].append({"name": n, "doc": doc(c), "int": issubclass(c, int), "members": [[k, v.value] for k, v in c.__members__.items()]})

# Event types in the order `Update.event_type` looks at them.
import ast, textwrap
_src = textwrap.dedent(inspect.getsource(T.Update.event_type.fget))
ir["events"] = [n.test.attr for n in ast.walk(ast.parse(_src)) if isinstance(n, ast.If) and isinstance(n.test, ast.Attribute)]
assert set(ir["events"]) == set(T.Update.model_fields) - {"update_id"}
_src = textwrap.dedent(inspect.getsource(T.Message.content_type.fget))
ir["content_types"] = [[n.test.attr, n.body[0].value.attr] for n in ast.walk(ast.parse(_src)) if isinstance(n, ast.If)]
for k, (ms, wh) in missing.items(): print("UNNAMED UNION", [getattr(m, "__name__", m) for m in ms], wh, file=sys.stderr)
json.dump(ir, open(sys.argv[1], "w"), indent=1, ensure_ascii=False)
print(len(ir["types"]), "types", len(ir["methods"]), "methods", len(ir["unions"]), "unions", len(ir["enums"]), "enums", sum(len(t["fields"]) for t in ir["types"]), sum(len(t["fields"]) for t in ir["methods"]), file=sys.stderr)
