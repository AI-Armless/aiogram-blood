"""Differential test of the filters: random inputs go through Python aiogram and the port (diff_filters/).

    python tools/diff_filters.py [cases per area] [seed] [area ...]

Areas: magic regex command member callback payload link state. BREAK=1 changes one answer of the port to
prove that a difference is noticed; SHOW=n prints more differences.
"""
import asyncio, copy, datetime, decimal, json, math, os, random, re, subprocess, sys, uuid
from enum import Enum, IntEnum
import warnings; warnings.simplefilter("ignore")
import aiogram.types as T
from aiogram import F
from aiogram.client.default import Default
from aiogram.filters import Command, CommandStart, ExceptionMessageFilter, StateFilter
from aiogram.filters import chat_member_updated as CM
from aiogram.filters.callback_data import CallbackData
from aiogram.filters.command import CommandException
from aiogram.fsm.state import State, StatesGroup
from aiogram.utils.deep_linking import create_deep_link
from aiogram.utils.payload import decode_payload, encode_payload
from magic_filter import AttrDict, MagicFilter
H = os.path.dirname(os.path.abspath(__file__)); D = json.load(open(os.path.join(H, "api.json")))
TY = {t["name"]: t for t in D["types"]}; UN = {u["name"]: u for u in D["unions"]}
N = int(sys.argv[1]) if len(sys.argv) > 1 else 500
R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
AREAS = sys.argv[3:] or "magic regex command member callback payload link state".split()
UTC = datetime.timezone.utc; EPOCH = datetime.datetime(1970, 1, 1, tzinfo=UTC)

WORDS = ["a", "", "hi", "Hello World", "привет Мир", "ПРИВЕТ", "😀 x😀", "ß", "ŉ ǅ", "ΑΣ ΣΑΣ", "İi", "line\nbreak\r\n", "  pad  ", "42", "-7", "1_000", "3.5", "٣", "a,b,,c", "/start x", "²", "Ⅷ", "\u00a0x\u2003", "aaa", "<b>&</b>", "e\u0301", "A1 b2", "\t", "nan", "0"]
def word(): return R.choice(WORDS) if R.random() < .8 else "".join(R.choice("abAB1 .,éЖß😀\n_-") for _ in range(R.randrange(8)))

# Random Telegram objects, as in diff_api.py ------------------------------------------------------
def val(t, depth, p):
    k = t["k"]
    if "lit" in t: return t["lit"]
    if k == "bool": return R.random() < .5
    if k == "i64": return R.choice([0, 1, -1, 7, 256, 257, -1001234567890, 2**52, R.randrange(10**6)])
    if k == "f64": return R.choice([0.0, 1.5, -3.25, 55.751244, 1e-7, 100.0, 2])
    if k == "str": return word()
    if k == "datetime": return R.choice([1, 1700000000, R.randrange(1, 2 * 10**9)])
    if k == "obj": return obj(t["n"], depth + 1, p)
    if k == "union":
        ms = UN[t["n"]]["members"]
        if depth > 3: ms = [m for m in ms if m["k"] == "str"] or ms
        return val(R.choice(ms), depth + 1, p)
    if k == "list": return [val(t["of"], depth + 1, p) for _ in range(R.randrange(0, 4) if depth < 4 else 0)]
    if k in ("opt", "def"): return val(t["of"], depth, p)
def obj(n, depth, p):
    o = {}
    for f in TY[n]["fields"]:
        if f["d"] is not None and "lit" not in f["t"] and R.random() > p / (1 + depth * 1.2): continue
        o[f["wire"]] = val(f["t"], depth, p)
    if R.random() < .05: o["zz_new"] = R.choice([1, "x", {"k": [1, None]}, None])
    return o

# Typed values ------------------------------------------------------------------------------------
def us(d): return round(d / datetime.timedelta(microseconds=1))
def enc(v):
    """A Python value in the notation of the host's `show`."""
    if v is None or isinstance(v, bool): return v
    if isinstance(v, Enum): return enc(v.value)
    if isinstance(v, int): return {"i": str(int(v))}
    if isinstance(v, float): return {"f": repr(v)}
    if isinstance(v, str): return v.replace("datetime.timezone.utc", "TzInfo(0)")  # the constants of this test
    if isinstance(v, uuid.UUID): return str(v)
    if isinstance(v, decimal.Decimal): return {"f": repr(float(v) + 0.0)}  # the port's Decimal has no negative zero
    if isinstance(v, tuple): return {"tuple": [enc(x) for x in v]}
    if isinstance(v, list): return {"list": [enc(x) for x in v]}
    if isinstance(v, (set, frozenset)): return {"set": [enc(x) for x in v]}
    if isinstance(v, type({}.keys())): return {"keys": [enc(x) for x in v]}
    if isinstance(v, (type({}.values()), type({}.items()))): return {"list": [enc(x) for x in v]}
    if isinstance(v, dict): return {"dict": [[enc(k), enc(x)] for k, x in v.items()]}
    if isinstance(v, datetime.datetime): return {"dt": us(v - EPOCH)}
    if isinstance(v, datetime.timedelta): return {"td": us(v)}
    if isinstance(v, datetime.date): return {"datetime.date": str(v)}
    if isinstance(v, datetime.time): return {"datetime.time": str(v)}
    if isinstance(v, bytes): return {"bytes": str(v)}
    if isinstance(v, re.Match): return match(v)
    if isinstance(v, Default): return {"default": v.name}
    if isinstance(v, T.TelegramObject): return {"obj": type(v).__name__, "json": None}
    if type(v).__name__ == "callable_iterator": return {"iter": [enc(x) for x in v]}
    if callable(v): return {"instance": "method"}
    return {"?": type(v).__name__}
def match(m):
    names = [""] * m.re.groups
    for k, i in m.re.groupindex.items(): names[i - 1] = k
    return {"match": [list(m.span(i)) if m.span(i) != (-1, -1) else None for i in range(m.re.groups + 1)], "names": names, "last": m.lastindex}
def dec(v):
    if not isinstance(v, dict): return v
    (k, x), = v.items()
    return {"i": int, "f": float, "dt": lambda x: EPOCH + datetime.timedelta(microseconds=x), "td": lambda x: datetime.timedelta(microseconds=x),
            "list": lambda x: [dec(i) for i in x], "tuple": lambda x: tuple(dec(i) for i in x), "set": lambda x: {dec(i) for i in x}, "dict": lambda x: {dec(a): dec(b) for a, b in x}}[k](x)
def norm(v):
    """Sets have no order; NaN is equal to itself here; objects are compared by type."""
    if isinstance(v, dict):
        if "set" in v: return {"set": sorted((norm(x) for x in v["set"]), key=lambda x: json.dumps(x, sort_keys=True))}
        if "obj" in v: return {"obj": v["obj"]}
        return {k: norm(x) for k, x in v.items()}
    if isinstance(v, list): return [norm(x) for x in v]
    if isinstance(v, str) and "{" in v and "}" in v: return "text of a set: " + "".join(sorted(v))
    return v

# Expressions -------------------------------------------------------------------------------------
import operator as O
CMP = {"eq": O.eq, "ne": O.ne, "lt": O.lt, "gt": O.gt, "le": O.le, "ge": O.ge}
BIN = {"add": O.add, "sub": O.sub, "mul": O.mul, "truediv": O.truediv, "floordiv": O.floordiv, "mod": O.mod, "pow": O.pow, "lshift": O.lshift, "rshift": O.rshift, "xor": O.xor, "and": O.and_, "or": O.or_}
FLAGS = {"i": re.I, "m": re.M, "s": re.S, "x": re.X, "a": re.A}
def flags(s): return sum(FLAGS[c] for c in s)
def drop_empty(v):
    if v is None or isinstance(v, (bool, int, float)) or len(v) == 0: raise ValueError
    return v
def build(ops):
    f = F
    arg = lambda a: build(a[1]) if a[0] == "F" else dec(a[1])
    for op in ops:
        k, a = op[0], op[1:]
        if k == "attr": f = f.attr_(a[0])
        elif k == "path":
            for n in a[0].split("."): f = f.attr_(n)
        elif k == "at" or k == "key": f = f[a[0]]
        elif k == "slice": f = f[slice(*a)]
        elif k == "any": f = f[...]
        elif k == "all": f = f[:]
        elif k == "select": f = f[build(a[0])]
        elif k == "extract": f = f.extract(build(a[0]))
        elif k == "cmp": f = CMP[a[0]](f, arg(a[1]))
        elif k == "bin": f = f.is_(arg(a[1])) if a[0] == "is" else f.is_not(arg(a[1])) if a[0] == "is_not" else BIN[a[0]](f, arg(a[1]))
        elif k == "rbin": f = getattr(f, "__r" + a[0] + "__")(arg(a[1]))
        elif k == "and": f = f & arg(a[0])
        elif k == "or": f = f | arg(a[0])
        elif k == "not": f = ~f
        elif k == "neg": f = -f
        elif k == "pos": f = +f
        elif k == "len": f = f.len()
        elif k in ("in", "not_in", "contains", "not_contains"): f = getattr(f, {"in": "in_"}.get(k, k))(arg(a[0]))
        elif k == "re": f = f.regexp(a[0], mode=a[1], flags=flags(a[2]))
        elif k == "func": f = f.func((lambda v: [v]) if a[0] == "wrap" else (lambda v: v))
        elif k == "cast": f = f.cast({"int": int, "float": float, "str": str, "bool": bool, "list": list, "tuple": tuple, "len": len, "drop": drop_empty}[a[0]])
        elif k == "as": f = f.as_(a[0])
        elif k == "call": f = f.attr_(a[0])(*[dec(x) for x in a[1]])
        else: raise SystemExit(k)
    return f

def const(like=None):
    """A constant, often of the kind of `like`."""
    if like is not None and R.random() < .7:
        if isinstance(like, bool): return R.random() < .5
        if isinstance(like, int): return {"i": str(R.choice([like, like + 1, 0, 2, -3]))} if abs(like) < 2**62 else {"i": "1"}
        if isinstance(like, float): return {"f": repr(R.choice([like, 0.5, -2.0]))}
        if isinstance(like, Enum): return like.value
        if isinstance(like, str): return R.choice([like, like.lower(), like[:1], word()])
        if isinstance(like, datetime.datetime): return R.choice([{"dt": us(like - EPOCH) + R.choice([0, 1000000, -5])}, {"td": R.randrange(-10**12, 10**12)}])
        if isinstance(like, datetime.timedelta): return {"td": R.choice([us(like), 5])}
        if isinstance(like, (list, tuple)) and len(like) < 5:
            try: return json.loads(json.dumps(enc(like))) if not re.search('"(json|default|match|iter|keys|[?])"', json.dumps(enc(like))) else {"list": []}
            except Exception: pass
    c = R.randrange(9)
    if c == 0: return None
    if c == 1: return R.random() < .5
    if c == 2: return {"i": str(R.choice([0, 1, 2, -1, 3, 7, 1000, 2**40]))}
    if c == 3: return {"f": repr(R.choice([0.0, 1.5, -2.0, 1e16, 1e-5, 0.1]))}
    if c in (4, 5): return word()
    if c == 6: return {"list": [const() for _ in range(R.randrange(3))]}
    if c == 7: return {"tuple": [word() for _ in range(R.randrange(3))]}
    return {"set": [{"i": str(x)} for x in R.sample(range(-2, 9), R.randrange(3))]}
def container(like):
    if isinstance(like, (str, int, float)) and R.random() < .8:
        items = [enc(like)] * (R.random() < .6) + [const(like) for _ in range(R.randrange(3))]
        kind = R.choice(["list", "tuple", "set"])
        if kind == "set" and any(isinstance(i, dict) and ({"list", "dict", "set", "tuple"} & set(i)) for i in items): kind = "list"
        if kind == "set":  # as Python keeps one of the equal members
            seen = []
            for i in items:
                if dec(i) not in [dec(x) for x in seen]: seen.append(i)
            items = seen
        return {kind: items}
    return const()
def operand(start, like, depth):
    if depth < 2 and R.random() < .2: return ["F", expr(start, depth + 1)]
    return ["V", const(like)]
STR_CALLS = [("lower", 0), ("upper", 0), ("casefold", 0), ("title", 0), ("capitalize", 0), ("swapcase", 0), ("strip", 1), ("lstrip", 1), ("rstrip", 1), ("startswith", 3), ("endswith", 3), ("split", 2), ("rsplit", 2),
             ("splitlines", 9), ("partition", 4), ("rpartition", 4), ("replace", 5), ("removeprefix", 4), ("removesuffix", 4), ("find", 6), ("rfind", 6), ("index", 6), ("rindex", 6), ("count", 6), ("zfill", 7), ("center", 8), ("ljust", 8), ("rjust", 8), ("join", 10)]
STR_CALLS += [(n, 0) for n in "isdigit isdecimal isnumeric isalpha isalnum isspace isupper islower istitle isascii isprintable".split()]
def piece(s):
    if s and R.random() < .7:
        i = R.randrange(len(s)); return s[i:i + R.choice([1, 1, 2, 3])]
    return word()
def shown(f):
    """`str(filter)` without addresses and modules, which the port doesn't have."""
    s = re.sub(r" at 0x[0-9a-f]+>", ">", str(f))
    return re.sub(r"<class '(?:[\w<>]+\.)+(\w+)'>", r"<class '\1'>", s)
def num(x): return None if x is None else {"i": str(x)}
def bound(n): return R.choice([None, None, 0, 1, 2, -1, -2, n, n + 1, -n - 1, R.randrange(-5, 9)])
TEMPLATES = ["{}", "{0!r}", "{:>8}", "{0:{1}}", "{0.year}", "{0[0]}", "{0[k]}", "{!s:^9}", "{{}}", "{", "}", "{0", "{x}", "{:,}", "{0:5}{0}", "{!a}", "{!x}", "{0.nope}", "{0[}", "{0[a]b}", "{:.3}", "{:*<12.4f}"]
SPECS = ["", "5", "<5", ">7", "^9", "*^9", "=6", "+", " ", "-", "#x", "#b", "08", "08.2f", ".3", ".0f", ".1f", ".2e", ".3g", "g", "e", "E", "G", "%", ".1%", ",", "_", ",.2f", "_x", "x", "X", "o", "b", "c", "d", "n", "s", ".2s", "z.1f", "+.3", "#.3g", "#g", "010,", "é>6", "5.", ",_", "q", "3q5", ".20f", ".17g", "015,.2f", "%Y-%m-%d", "%H:%M", "#.0f", "#.0e", ".0", "#.1", "012_b"]
PERCENTS = ["%s", "%r", "%5s", "%-7s|", "%.2s", "%d", "%05d", "%+d", "% d", "%x", "%#x", "%X", "%o", "%#o", "%e", "%.1e", "%f", "%.3f", "%g", "%08.2f", "%-8.1f|", "%c", "%%", "%", "%q", "%(k)s", "%(k)5s", "%*d", "%.*f", "%s %s", "a%sb", "%a", "%.5d", "%ld", "%i", "%(k", "%+.2e", "%#.3g", "%5%", "x"]
def formatted(v, depth):
    """Formatting of a value, and of texts with values. `rcall` is `template.format(value)`, always the last step."""
    k = R.randrange(4) if depth == 0 else 0
    spec = R.choice(SPECS)
    if k == 0: return ["rbin", "mod", ["V", R.choice(PERCENTS)]]
    if k == 1: return ["rcall", "{:" + spec + "}" if R.random() < .7 else R.choice(TEMPLATES)]
    if k == 2: return ["cast", "str"]
    return ["rcall", R.choice(TEMPLATES)]
def str_call(s):
    if R.random() < .18: return R.choice([["call", "format", [const() for _ in range(R.randrange(3))]], ["call", "format_map", [{"dict": [["k", const()], ["x", {"i": "3"}]]}]], ["bin", "mod", ["V", const()]], ["bin", "mod", ["V", {"tuple": [const(), const()]}]],
        ["bin", "mod", ["V", {"dict": [["k", const()]]}]], ["call", "expandtabs", R.choice([[], [num(4)], [num(0)], [num(-1)]])], ["call", "isidentifier", []], ["call", "translate", [{"dict": [[{"i": str(ord(piece(s)[:1] or "a"))}, R.choice([None, "xy", {"i": "98"}])]]}]],
        ["call", "maketrans", R.choice([["ab", "cd"], ["ab", "cd", "x"], ["a", "bc"], [{"dict": [["a", "b"], [{"i": "5"}, None]]}], [{"dict": [["ab", "b"]]}]])], ["call", "encode", R.choice([[], ["utf-8"], ["ascii"], ["latin-1", "replace"], ["ASCII", "ignore"]])]])
    n, shape = R.choice(STR_CALLS)
    a = {0: lambda: [], 1: lambda: R.choice([[], [None], ["abx "], [piece(s)]]), 2: lambda: R.choice([[], [None, num(R.randrange(-1, 3))], [piece(s) or ","], [piece(s) or ",", num(R.randrange(-1, 3))]]),
         3: lambda: R.choice([[piece(s)], [piece(s), num(bound(len(s)))], [piece(s), num(bound(len(s))), num(bound(len(s)))], [{"tuple": [piece(s), word()]}], [{"list": [piece(s)]}]]),
         4: lambda: [piece(s)], 5: lambda: [piece(s), word()] + R.choice([[], [num(R.randrange(-1, 3))]]), 6: lambda: [piece(s)] + R.choice([[], [num(bound(len(s)))], [num(bound(len(s))), num(bound(len(s)))]]),
         7: lambda: [num(R.randrange(-2, 12))], 8: lambda: [num(R.randrange(-2, 12))] + R.choice([[], ["*"], ["é"], ["ab"]]), 9: lambda: R.choice([[], [True]]), 10: lambda: [{"list": [word(), word()]}]}[shape]()
    return ["call", n, a]
PATTERNS = [r"(\d+)", r"^(\w+)", r"\w+", r"(?P<first>\w)(?P<rest>\w*)", r"\s", r"[а-я]+", r"(a)|(b)", r".", r"", r"x*", r"\b", r"(?i)hello", r"\S+\s\S+", r"[^a-z]+$", r"(.)\1", r"\D+", r".*", r"\W"]
def tame(op, v):
    """Keeps Python from computing a power or a text of astronomic size."""
    if op[0] in ("bin", "rbin") and op[1] in ("pow", "lshift", "mul"):
        small = not isinstance(v, (int, float)) or abs(v) < 70
        if op[0] == "rbin" and op[1] != "mul" and not small: return ["rbin", "add", op[2]]
        if op[2][0] == "F" or isinstance(op[2][1], dict) and ("i" in op[2][1] or "f" in op[2][1]): op = [op[0], op[1], ["V", R.choice([{"i": str(R.randrange(-3, 9))}, {"f": "0.5"}])]]
    return op
def step(v, start, depth): return tame(any_step(v, start, depth), v)
def any_step(v, start, depth):
    """A step that suits the value, or any step."""
    wild = R.random() < .12
    if R.random() < .06: return formatted(v, depth)
    if not wild:
        if isinstance(v, T.TelegramObject):
            fs = list(type(v).model_fields) + ["zz_new"] + [p for p in ("full_name", "url", "content_type", "shifted_id", "event_type", "event") if isinstance(getattr(type(v), p, None), property)]
            present = [f for f in fs if f in ("event", "event_type") or getattr(v, f, None) is not None]
            if R.random() < .85: return ["attr", R.choice(present if present and R.random() < .8 else fs)]
        elif isinstance(v, str) and R.random() < .6: return R.choice([str_call(v), str_call(v), ["re", R.choice(PATTERNS), R.choice(["match", "search", "findall", "finditer", "fullmatch"]), R.choice(["", "", "i", "s", "m", "a"])],
                                                                     ["at", R.randrange(-4, 5)], ["slice", bound(3), bound(3), R.choice([None, None, 1, 2, -1, -2, 0])], ["cast", R.choice(["int", "float"])]])
        elif isinstance(v, (list, tuple)) and R.random() < .7: return R.choice([["at", R.randrange(-3, 4)], ["any"], ["all"], ["slice", bound(3), bound(3), R.choice([None, 1, -1, 2])], ["extract", sub(v, depth)], ["call", "count", [const(v[0] if v else None)]], ["call", "index", [const(v[0] if v else None)]], *([["call", R.choice(["pop", "clear", "reverse", "sort", "append", "extend", "remove", "insert", "copy"]), R.choice([[], [num(0)], [const(v[0] if v else None)], [num(1), const()]])]] * (type(v) is list))])
        elif isinstance(v, re.Match) and R.random() < .8: return R.choice([["call", "group", []], ["call", "group", [num(R.randrange(4))]], ["call", "group", [num(0), num(1)]], ["call", "groups", []], ["call", "groupdict", []], ["call", "start", []], ["call", "span", [num(1)]], ["at", R.randrange(3)], ["key", "first"], ["call", "expand", [R.choice([r"<\\1>", r"\\g<0>!", r"\\g<first>", r"\\n\\t", "x", r"\\9", r"\\g<x>", r"\\q", "\\\\", r"\\07"])]], ["attr", R.choice(["string", "lastindex", "lastgroup", "pos", "endpos"])]])
        elif isinstance(v, dict) and R.random() < .7: return R.choice([["key", R.choice([k for k in v if isinstance(k, str)] + ["k"])], ["call", "get", [R.choice([*map(str, v)] + ["k"])]], ["call", "get", ["nope", const()]], ["call", R.choice(["keys", "values", "items", "copy", "clear", "popitem"]), []], ["call", R.choice(["pop", "setdefault"]), R.choice([["k"], ["nope"], ["nope", const()]])], ["call", "update", R.choice([[], [{"dict": [["a", "b"]]}], [num(5)]])], ["attr", "k"], ["any"]])
        elif isinstance(v, datetime.datetime) and R.random() < .7: return R.choice([["attr", R.choice(["year", "month", "day", "hour", "minute", "second", "microsecond"])], ["call", R.choice(["timestamp", "isoformat", "weekday", "isoweekday", "date", "time", "toordinal", "ctime", "tzname", "utcoffset", "dst"]), []], ["call", "strftime", [R.choice(["%Y-%m-%d %H:%M:%S.%f", "%a %A %b %B %d %j %U %W %w %u", "%I:%M %p %y %z %Z", "%c|%x|%X", "%G-W%V-%u %F %T %D %R %r", "%e %k %l %s %C %h%n%t%%", "%:z %", "ж%Yé", "%Q"])]], ["call", "isoformat", R.choice([[" "], ["T", "hours"], ["_", "milliseconds"], ["xx"], [" ", "nope"]])], ["call", "replace", [num(R.choice([2020, 1999, 0, 10000])), num(R.choice([1, 2, 13])), num(R.choice([1, 29, 31, 30]))][:R.randrange(4)]], ["bin", R.choice(["add", "sub"]), ["V", const(v)]]])
        elif isinstance(v, (datetime.date, datetime.time)) and R.random() < .8: return R.choice([["call", R.choice(["isoformat", "weekday", "ctime", "toordinal", "tzname"]), []], ["call", "strftime", [R.choice(["%d.%m.%Y", "%H:%M", "%A"])]], ["attr", R.choice(["year", "day", "hour", "minute", "microsecond"])], ["bin", R.choice(["add", "sub"]), ["V", {"td": R.randrange(-10**12, 10**12)}]], ["cast", "str"]])
        elif isinstance(v, bytes) and R.random() < .8: return R.choice([["len"], ["at", R.randrange(-3, 4)], ["slice", bound(3), bound(3), None], ["call", "decode", R.choice([[], ["ascii"], ["latin-1"]])], ["call", "hex", []], ["cast", "str"], ["cast", "list"], ["contains", ["V", {"i": "97"}]], ["any"], ["bin", "add", ["V", "x"]]])
        elif isinstance(v, (set, frozenset)) and R.random() < .8: return ["call", R.choice(["union", "intersection", "difference", "symmetric_difference", "issubset", "issuperset", "isdisjoint", "copy", "add", "discard", "remove", "clear"]), R.choice([[], [{"set": [{"i": "1"}]}], [{"list": [{"i": "2"}, {"i": "7"}]}], [num(1)]])]
        elif isinstance(v, datetime.timedelta) and R.random() < .8: return R.choice([*[[R.choice(["bin", "bin", "rbin"]), R.choice(["mul", "truediv", "floordiv"]), ["V", R.choice([num(R.choice([0, 2, 3, -7])), {"f": R.choice(["1.5", "0.1", "-2.5", "0.0", "3.3333", "1e-7"])}])]]] * 3, ["attr", R.choice(["days", "seconds", "microseconds"])], ["call", "total_seconds", []], ["bin", R.choice(["add", "sub"]), ["V", const(v)]], ["neg"]])
        elif isinstance(v, (int, float)) and R.random() < .5: return [R.choice(["bin", "rbin"]), R.choice(["add", "sub", "mul", "truediv", "floordiv", "mod", "pow", "lshift", "rshift", "xor", "and", "or"]), ["V", const(v)]]
    k = R.choice("attr at key slice any all select cmp cmp cmp cmp bin rbin and or not neg pos len in in not_in contains not_contains re func cast cast extract as call is".split())
    if k == "attr": return ["attr", R.choice(["text", "id", "chat", "nope", "lower", "first_name"])]
    if k == "at": return ["at", R.randrange(-3, 4)]
    if k == "key": return ["key", R.choice(["k", "text"])]
    if k == "slice": return ["slice", bound(3), bound(3), None]
    if k in ("any", "all", "not", "neg", "pos", "len"): return [k]
    if k in ("select", "extract"): return [k, sub(v, depth)]
    if k == "cmp": return ["cmp", R.choice(list(CMP)), operand(start, v, depth)]
    if k == "is": return ["bin", R.choice(["is", "is_not"]), ["V", R.choice([None, True, False])]]
    if k in ("bin", "rbin"): return [k, R.choice(list(BIN)[:10] if k == "bin" else list(BIN)), operand(start, v, depth) if k == "bin" else ["V", const(v)]]
    if k in ("and", "or"): return [k, operand(start, v, depth) if R.random() < .2 else ["F", expr(start, depth + 1)]]
    if k in ("in", "not_in"): return [k, ["V", container(v)]]
    if k in ("contains", "not_contains"): return [k, ["V", const(v[0] if isinstance(v, (list, tuple, str)) and len(v) else None)]]
    if k == "re": return ["re", R.choice(PATTERNS), R.choice(["match", "search"]), ""]
    if k == "func": return ["func", R.choice(["id", "wrap"])] if plain(v) else ["len"]
    if k == "cast": return ["cast", R.choice(["int", "float", "str", "bool", "list", "tuple", "len"] + ["drop"] * plain(v))]
    if k == "as": return ["as", R.choice(["x", "match"])]
    return str_call("abc")
def plain(v):
    """A plain function gets JSON, so only values JSON can hold come back the same."""
    return v is None or type(v) in (bool, str) or type(v) is int and abs(v) < 2**63 or type(v) is list and all(map(plain, v))
def sub(v, depth):
    try: item = next(iter(v))
    except Exception: item = v
    return expr(item, depth + 1) if depth < 2 else [["cmp", "eq", ["V", const(item)]]]
def expr(start, depth=0):
    ops, v = [], start
    for _ in range(R.choice([1, 2, 3, 4, 5, 6] if depth == 0 else [1, 2, 3])):
        ops.append(step(v, start, depth))
        if ops[-1][0] == "rcall": break
        if ops[-1][0] in ("any", "all"):
            try: v = next(iter(v)); continue
            except Exception: pass
        try: v = run(ops, start)
        except Exception: break
        except SystemExit: ops.pop(); break
        if isinstance(v, int) and abs(v) > 2**200 or isinstance(v, (str, list)) and len(v) > 5000: ops.pop(); break
    return ops
CHANGING = {"pop", "popitem", "clear", "reverse", "sort", "append", "extend", "remove", "insert", "setdefault", "update", "add", "discard"}
def run(ops, start):
    # These methods change the event in Python, and only a copy in the port.
    if re.search('"call", "(%s)"' % "|".join(CHANGING), json.dumps(ops)):
        start = attrdict(start) if isinstance(start, AttrDict) else copy.deepcopy(start)
        if '["F"' in json.dumps(ops): raise SystemExit
    if ops and ops[-1][0] == "rcall": return ops[-1][1].format(build(ops[:-1]).resolve(start))
    return build(ops).resolve(start)

class Err(str): """The class of an exception Python raised."""
jobs, want = [], []
def case(job, answer): jobs.append(job); want.append(answer)
def outcome(fn):
    try: return enc(fn())
    except Exception as e: return Err(type(e).__name__)
ROOTS = ["Update"] * 2 + ["Message"] * 6 + ["CallbackQuery", "ChatMemberUpdated", "InlineQuery", "User", "Chat", "Poll"]
def attrdict(v): return AttrDict({k: attrdict(x) for k, x in v.items()}) if isinstance(v, dict) else [attrdict(x) for x in v] if isinstance(v, list) else v
def magic():
    if R.random() < .1:
        raw = {"k": R.choice([word(), 5, None, [1, 2], {"k": "x", "id": 3}]), "text": word(), "id": R.randrange(99), "args": [word(), word()]}
        start, name = attrdict(raw), ""
    else:
        name = R.choice(ROOTS); raw = obj(name, 0, R.choice([.15, .5, 1]))
        if name == "Update" and R.random() < .95: raw = {"update_id": 1, (e := R.choice(D["events"][:12])): val(next(f["t"] for f in TY["Update"]["fields"] if f["name"] == e), 0, .5)}
        try: start = getattr(T, name).model_validate(raw)
        except Exception: return
    for _ in range(4):
        ops = expr(start)
        case({"op": "magic", "type": name, "value": raw, "expr": ops}, outcome(lambda: run(ops, start)))

ATOMS = ["a", "b", "ab", ".", r"\w", r"\d", r"\s", r"\W", r"\D", r"\S", "[a-c]", "[^a]", r"[\w-]", r"[^\W\d]", r"[\Wa]", "é", "[а-яё]", "😀", r"\.", r"\u0431", r"\x41", "(a)", "(?:ab)", "(?P<n{}>b)", "(a|ab)", "(?=a)", "(?!b)", "(?<=a)", "(?<!b)", r"\b", r"\B", "^", "$", r"\A", r"\Z", "(?i:B)", "(?>a*)", r"\1", "[]x]", "[a\\-z]", "{", "}", " ", "#", r"\n", "(?#c)", "()", "i", "İ", "[^ı]", "[h-j]", "(?P=n0)", r"\0", r"\101"]
QUANT = ["", "", "", "", "*", "+", "?", "*?", "+?", "{2}", "{1,}", "{,2}", "{0,1}?", "*+", "??"]
ALPH = "aabbcB AXЖйéß1٣_-.\n 😀{}#xiİıI"
def regex():
    for _ in range(4):
        n = iter(range(9)); pat = "".join(R.choice(ATOMS).replace("{}>", f"{next(n, 0)}>") + R.choice(QUANT) + ("|" if R.random() < .1 else "") for _ in range(R.choice([1, 2, 3, 4, 5])))
        fl = "".join(sorted(set(R.choice(["", "", "i", "m", "s", "x", "a"]) for _ in range(2)))); text = "".join(R.choice(ALPH) for _ in range(R.randrange(12)))
        mode = R.choice(["match", "search", "findall", "finditer", "fullmatch"])
        def go():
            r = getattr(re.compile(pat, flags(fl)), mode)(text)
            return {"raw": [[x] if isinstance(x, str) else list(x) for x in r] if mode == "findall" else [match(x) for x in r] if mode == "finditer" else r and match(r)}
        try: w = go()
        except re.error: w = Err("error")
        case({"op": "regex", "pattern": pat, "flags": fl, "mode": mode, "text": text}, w)

class FakeBot:
    def __init__(self, names): self.names = names
    async def usernames(self): return self.names
LOOP = asyncio.new_event_loop()
def command():
    names = R.choice([[], ["tbot"], ["TBot", "tbot_ai"], ["Ümlaut"]])
    magic_ = R.choice([None, None, [["attr", "args"]], [["attr", "args"], ["as", "args"]], [["attr", "mention"], ["cmp", "eq", ["V", None]]], [["attr", "regexp_match"], ["call", "group", [{"i": "1"}]]], [["attr", "args"], ["cast", "int"], ["as", "n"]], [["attr", "text"], ["len"], ["cmp", "gt", ["V", {"i": "8"}]]], [["attr", "nope"]], [["attr", "command"], ["cmp", "lt", ["V", {"i": "1"}]]]])
    m = build(magic_) if magic_ else None
    word_ = lambda: R.choice(["start", "Start", "START", "help", "test42", "ß", "SS", "привет", "ПРИВЕТ", "", "sta", "ſtart"])
    job = {"op": "command", "ignore_case": R.random() < .4, "ignore_mention": R.random() < .2, "usernames": names, "magic": magic_}
    opts = {"ignore_case": job["ignore_case"], "ignore_mention": job["ignore_mention"], "magic": m}
    if R.random() < .4:
        job |= {"start": True, "deep_link": R.choice([None, True, False]), "encoded": R.random() < .5}
        c = CommandStart(deep_link=job["deep_link"], deep_link_encoded=job["encoded"], **opts)
    else:
        cs = [R.choice([word_() or "x", {"re": R.choice([r"test(\d+)", r"(?i)start", r"\w+", r"h(e)l", r"(?P<n>s).*t$", r""]), "flags": R.choice(["", "i"])}]) for _ in range(R.choice([1, 1, 2, 3]))]
        job |= {"commands": cs, "prefix": R.choice(["/", "/", "/!", "!", "", "😀/"])}
        c = Command(*[x if isinstance(x, str) else re.compile(x["re"], flags(x["flags"])) for x in cs], prefix=job["prefix"], **opts)
    if R.random() < .2: return case(job | {"shown": True}, shown(c))
    args = R.choice(["", "", " ", " 42", " a b  c ", "\nx", "\u00a0y", " dGVzdA", " 0L_RgNC40LLQtdGC", " a", " abcde", " _w", " 8J+YgA", "  ==", " " + encode_payload(word())])
    named = [x for x in job.get("commands", ["start"]) if isinstance(x, str)] + ["test7", "start", "hel"] * (R.random() < .3)
    lead = R.choice(job.get("prefix") or "/") if R.random() < .8 else R.choice(["/", "!", "", "😀", " /", "//"])
    text = lead + (R.choice(named) if named and R.random() < .7 else word_()) + R.choice(["", "", "", "@tbot", "@TBOT", "@tbot_ai", "@other", "@", "@tbot@x", "@ÜMLAUT"]) + args
    job["text"] = text
    async def go():
        try: o = await c.parse_command(text=text, bot=FakeBot(names))
        except CommandException: return False
        return o
    def answer():
        if not text: return {"raw": False}   # the message filter never gets here
        o = LOOP.run_until_complete(go())
        if o is False: return {"raw": False}
        return {"raw": [o.prefix, o.command, o.mention, o.args, match(o.regexp_match) if o.regexp_match else None, enc(o.magic_result), o.text]}
    try: w = answer()
    except Exception as e: w = Err(type(e).__name__)
    case(job, w)

STATUS = ["creator", "administrator", "member", "restricted", "left", "kicked"]
class Member:
    def __init__(self, d): self.status = d["status"]; self.__dict__.update(d)
def member():
    mk = lambda: R.choice(["", "", "+", "-"]) + R.choice(STATUS)
    # Python's groups drop the same marker object only; the port drops equal ones.
    made = {}
    marker = lambda s: made.setdefault(s, +CM._MemberStatusMarker(s[1:]) if s[0] == "+" else -CM._MemberStatusMarker(s[1:]) if s[0] == "-" else CM._MemberStatusMarker(s))
    group = lambda g: CM._MemberStatusGroupMarker(*map(marker, g))
    def rule():
        k = R.choice(["marker", "group", "to", "to", "from", "named", "named", "invert"])
        gs = lambda: [mk() for _ in range(R.choice([1, 1, 2, 3, 4]))]
        if k == "marker": s = mk(); return [k, s], marker(s)
        if k == "group": g = gs(); return [k, g], group(g)
        if k == "to": a, b = gs(), gs(); return [k, a, b], group(a) >> group(b)
        if k == "from": a, b = gs(), gs(); return [k, a, b], group(a) << group(b)
        if k == "named": n = R.choice(["IS_MEMBER", "IS_ADMIN", "IS_NOT_MEMBER", "JOIN_TRANSITION", "LEAVE_TRANSITION", "PROMOTED_TRANSITION"]); return [k, n], getattr(CM, n)
        while True:
            r, p = rule()
            if isinstance(p, CM._MemberStatusTransition): return [k, r], ~p
    def who():
        d = {"status": R.choice(STATUS)}
        if d["status"] == "restricted" or R.random() < .05: d["is_member"] = R.random() < .5
        return d
    r, p = rule(); old, new = who(), who()
    f = CM.ChatMemberUpdatedFilter(p)
    class E: old_chat_member = Member(old); new_chat_member = Member(new)
    case({"op": "member", "rule": r, "old": old, "new": new}, {"raw": [LOOP.run_until_complete(f(E())), str(p), f"ChatMemberUpdatedFilter(member_status_changed={p})"]})

class Color(str, Enum): Red = "red"; Green = "Green"
class One(CallbackData, prefix="one"):
    s: str; i: int; f: float; b: bool
class Two(CallbackData, prefix="two", sep="|"):
    u: uuid.UUID; d: decimal.Decimal; c: Color; m: int | float; n: int | str
class Opt(CallbackData, prefix="opt"):
    a: int | None
    b: str | None = None
    c: int | None = 5
    d: str | None = ""
    e: str = "x"
    g: int = 7
    h: bool | None = True
    j: str = ""
class Wide(CallbackData, prefix="w", sep="--"):
    note: str; n: int; tail: str
CLS = {"One": One, "Two": Two, "Opt": Opt, "Wide": Wide}
def callback():
    w = lambda: R.choice(["", "a", "te:st", "x" * R.randrange(1, 70), "-", "--", "a-", "😀" * R.randrange(1, 18), "42", "None", word()])
    i = lambda: R.choice([0, 1, -5, 42, 2**62, R.randrange(-10**9, 10**9)]); o = lambda f: None if R.random() < .4 else f()
    name = R.choice(list(CLS)); cls = CLS[name]
    v = {"One": lambda: {"s": w(), "i": i(), "f": R.choice([0.0, 1.5, 1e16, 1e-5, -2.25, 1e22, 0.1, 123456.789]), "b": R.random() < .5},
         "Two": lambda: {"u": str(uuid.UUID(int=R.getrandbits(128))), "d": R.choice(["9.99", "0.10", "5", "-3.50", "100"]), "c": R.choice(["red", "Green"]), "m": R.choice([1, 2.5, -7]), "n": R.choice([5, "x", "5", ""])},
         "Opt": lambda: {"a": o(i), "b": o(w), "c": o(i), "d": o(w), "e": w(), "g": i(), "h": o(lambda: R.random() < .5), "j": w()},
         "Wide": lambda: {"note": w(), "n": i(), "tail": w()}}[name]()
    x = cls(**v)
    packed = outcome(x.pack)
    case({"op": "pack", "class": name, "value": v}, packed)
    parts = lambda: R.choice(["", "1", "0", "42", " 42", "+1", "1_0", "1.0", "1.5", "true", "Off", "yes", "x", "red", "Green", "1e3", "nan", "-0", ".5", "1__0", "\u0663", "123e4567e89b12d3a456426655440000", "{123e4567-e89b-12d3-a456-426655440000}", "0.10", word()])
    if not isinstance(packed, Err) and R.random() < .5: data = packed
    else:
        sep = cls.__separator__; data = sep.join([R.choice([cls.__prefix__] * 9 + ["zz"])] + [parts() for _ in range(len(cls.model_fields) + R.choice([0] * 9 + [1, -1]))])
        if name == "Two" and data.count("|") == 5:
            p = data.split("|"); p[1] = R.choice([p[1], uuid.UUID(int=R.getrandbits(128)).hex, str(uuid.uuid4())]); p[2] = R.choice([p[2], "9.99", "5", "0.10"]); p[3] = R.choice([p[3], "red", "Green"]); data = "|".join(p)
    def go():
        y = cls.unpack(data)
        return {"raw": [enc(getattr(y, f)) for f in cls.model_fields]}
    try: a = go()
    except Exception as e: a = Err(type(e).__name__)
    case({"op": "unpack", "class": name, "text": data}, a)
    if R.random() < .05: rule = R.random() < .5; case({"op": "typed", "rule": rule}, shown(One.filter(F.i == 1) if rule else One.filter()))
def payload():
    s = R.choice([word(), word() + word(), "".join(chr(R.choice([R.randrange(32, 127), R.randrange(0x400, 0x500), 0x1F600])) for _ in range(R.randrange(20)))])
    case({"op": "encode", "text": s}, encode_payload(s))
    b = R.choice([encode_payload(s), "".join(R.choice("abcXYZ019-_+/= .é") for _ in range(R.randrange(12))), encode_payload(s)[:-1]])
    def go():
        try: return decode_payload(b)
        except Exception as e: raise type(type(e).__name__, (Exception,), {})()
    case({"op": "decode", "text": b}, outcome(go))
    if R.random() < .2:
        pat, fl = R.choice(["a", "it's", '"', "x\n\\d", "(?i)a", "(?ms)^é", "😀" * 250, "a" * 199]), R.choice(["", "", "i", "ims", "ax", "imsxa"])
        case({"op": "message", "pattern": pat, "flags": fl}, shown(ExceptionMessageFilter(re.compile(pat, flags(fl)))))
def link():
    s = R.choice([word(), "p" * R.choice([0, 1, 47, 48, 49, 63, 64, 65, 383, 384, 385, 511, 512, 513]), "ok-_1", encode_payload(word())])
    j = {"op": "link", "username": R.choice(["tbot", "My_Bot"]), "kind": R.choice(["start", "startgroup", "startapp"]), "text": s, "encode": R.random() < .5}
    if R.random() < .3: j["app_name"] = R.choice(["app", ""])
    case(j, outcome(lambda: create_deep_link(j["username"], j["kind"], s, app_name=j.get("app_name"), encode=j["encode"])))
def state():
    class Form(StatesGroup):
        name = State(); age = State()
        class Inner(StatesGroup): deep = State()
    groups = {"Form": (Form, ["Form:name", "Form:age", "Form.Inner:deep"]), "Inner": (Form.Inner, ["Form.Inner:deep"])}
    pick = lambda: R.choice([(None, None), ("*", "*"), ("Form:age", "Form:age"), (Form, groups["Form"][1]), (Form.Inner, groups["Inner"][1]), (Form.Inner(), groups["Inner"][1]), (Form.name, {"group": "Form", "name": "name"}), (State("x"), {"name": "x"}), (State("x", group_name="G"), {"group": "G", "name": "x"}), (State(state="*"), {"name": "*"})])
    rs = [pick() for _ in range(R.choice([1, 1, 2, 3]))]; raw = R.choice([None, "Form:name", "Form:age", "Form.Inner:deep", "@:x", "G:x", "x", "*", ""])
    f = StateFilter(*[p for p, _ in rs])
    # The port knows a group by its states.
    texts = StateFilter(*[x for p, r in rs for x in ([State(n.split(":")[1], group_name=n.split(":")[0]) for n in r] if isinstance(r, list) else [p])])
    case({"op": "state", "states": [r for _, r in rs], "raw": raw}, {"raw": [bool(LOOP.run_until_complete(f(None, raw_state=raw))), shown(texts)]})

exe = os.environ.get("DIFF_FILTERS", os.path.join(H, "..", "target", "diff_filters"))
failed = False
for area in AREAS:
    jobs, want = [], []
    while len(jobs) < N: globals()[area]()
    lines = []
    for i in range(0, len(jobs), 500):  # in batches, to keep memory low
        part = jobs[i:i + 500]
        got = subprocess.run([exe], input="\n".join(json.dumps(j) for j in part) + "\n", capture_output=True, text=True)
        out = got.stdout.split("\n")[:-1]
        if got.returncode or len(out) != len(part): raise SystemExit(f"{area}: the host stopped with {got.returncode} after {len(out)} of {len(part)} answers: {got.stderr[-1500:]}")
        lines += out
    if os.environ.get("BREAK"): lines[len(lines) // 2] = '"broken"'
    bad, errors, unported, truthy = [], 0, {}, 0
    for j, w, g in zip(jobs, want, lines):
        if g.startswith("!NotImplementedError") or g.startswith("!OverflowError: the result") or g.startswith("!re.error: conditional") :
            k = g.split(":", 1)[1][:60]
            unported[k] = unported.get(k, 0) + 1; continue
        if isinstance(w, Err) and g.startswith("!"):
            if w == g[1:].split(":")[0] or area == "regex": errors += 1; continue
        elif not g.startswith("!") and not isinstance(w, Err):
            try: x = json.loads(g)
            except Exception: x = g
            if norm(x) == norm(w["raw"] if isinstance(w, dict) and "raw" in w else w): truthy += x not in (None, False, [], ""); continue
        bad.append((j, w, g))
    failed |= bool(bad)
    print(f"{area}: {len(jobs)} cases, {len(jobs) - len(bad) - sum(unported.values())} equal ({errors} errors of both, {truthy} other than empty), {sum(unported.values())} refused as not ported, {len(bad)} differ")
    for k, n in sorted(unported.items(), key=lambda x: -x[1])[:5]: print("   not ported:", n, k)
    for j, w, g in bad[:int(os.environ.get("SHOW", 5))]:
        print("  --", json.dumps(j if area != "magic" else {"expr": j["expr"], "type": j["type"], "value": j["value"]}, ensure_ascii=False)[:int(os.environ.get("W", 700))]); print("     want", ("raises " if isinstance(w, Err) else "") + json.dumps(w, ensure_ascii=False)[:300]); print("     got ", g[:300])
sys.exit(failed)
