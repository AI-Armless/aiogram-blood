"""Looks for inputs that end the port. A trap (a cut inside of a letter, an overflow, an index out of a list) ends the
whole program, where Python would raise an exception, so nothing that comes from outside may cause one.

usage: fuzz.py [ROUNDS] [SEED] [tool ...]      tools: api invalid shortcuts text filters dispatch fsm scene world modeling actors

Each comparison tool makes its usual inputs for the programs in target/. They are kept, spoiled (letters of several bytes in the
place of others, huge numbers, lists and texts cut short or repeated) and given to the same program. Its answers don't matter,
only that it gives one to every line. The line that ends it is found by halving and printed.
"""
import json, os, random, re, resource, subprocess, sys, tempfile
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(H)
ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 3; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1; R = random.Random(SEED)
TOOLS = {"api": ["diff_api.py", "2"], "invalid": ["diff_invalid.py"], "shortcuts": ["diff_shortcuts.py"], "text": ["diff_text.py", "150"], "filters": ["diff_filters.py", "400"],
         "dispatch": ["diff_dispatch.py", "400"], "fsm": ["diff_fsm.py", "40"], "scene": ["diff_scene.py", "60"], "modeling": ["diff_modeling.py", "15"], "actors": ["diff_actors.py", "15"],
         **{"world_" + p: ["diff_world.py", p, "200"] for p in "named floods rules world rich synth passed modes markup commands".split()}}
SPY = '''
import json, os, subprocess
real = subprocess.run
def run(cmd, *a, **k):
    exe = cmd[0] if isinstance(cmd, (list, tuple)) else cmd
    if k.get("input") and "target" in str(exe):
        d = os.environ["FUZZ_KEEP"]; n = len(os.listdir(d)); data = k["input"]
        open(os.path.join(d, f"{n:03}.json"), "w").write(json.dumps({"cmd": [str(c) for c in (cmd if isinstance(cmd, (list, tuple)) else [cmd])], "input": data.decode() if isinstance(data, bytes) else data}))
    return real(cmd, *a, **k)
subprocess.run = run
'''
WIDE = ["ы", "é", "日", "😀", "\u2028", "İ", "ß", "\u0301", "\U0010ffff"]; NUMBERS = [0, -1, 1, 2**63 - 1, -2**63, 2**53, 2**31, -2**31, 4294967296, 10**18, 1e308, -1e308, 5e-324]
def text(s):
    b = s.encode("utf-8", "surrogatepass"); how = R.randrange(7)
    if how == 0 or not b: return R.choice(WIDE) + s
    if how == 1: return s + R.choice(WIDE)
    if how == 2: return s * R.choice([2, 3, 50]) if len(s) < 200 else s[:7]
    if how == 3: i = R.randrange(len(s) + 1); return s[:i]
    if how == 4: i = R.randrange(len(s) + 1); return s[:i] + R.choice(WIDE) + s[i:]
    # The same number of bytes, but other letters: what fits by length and not by borders.
    i = R.randrange(len(s)); out = s[:i]; left = len(s[i:].encode("utf-8", "surrogatepass")) if how == 5 else R.randrange(1, 5); tail = "" if how == 5 else s[i + left:]
    while left > 0:
        w = R.choice([x for x in WIDE + ["a", "0"] if len(x.encode()) <= left]); out += w; left -= len(w.encode())
    return out + tail
SOFT = set()  # jobs whose host program itself needs lists of a certain length: only their texts are spoiled
def spoil(v, p, soft, top=True):
    if isinstance(v, dict): return {k: x if top and k in ("op", "name", "kind") else spoil(x, p, soft, False) for k, x in v.items()}
    if isinstance(v, list):
        v = [spoil(x, p, soft, False) for x in v]
        if not soft and v and R.random() < p / 3: v = R.choice([v[:-1], v + v[:2], []])
        return v
    if isinstance(v, str) and v[:1] in ("{", "["):
        try: return json.dumps(spoil(json.loads(v), p, soft, False), ensure_ascii=R.random() < .5)
        except ValueError: pass
    if R.random() > p: return v
    if isinstance(v, str): return text(v)
    if soft or isinstance(v, bool) or v is None: return v
    return R.choice(NUMBERS) if R.random() < .7 else -v
def job_kind(name, v): return name, str(v.get("op") if isinstance(v, dict) else ""), str(v.get("name") if isinstance(v, dict) and name == "text" else "")
def spoiled_lines(name, lines):
    out = []
    for l in lines:
        try: v = json.loads(l)
        except ValueError: continue
        if name == "fsm" and v.get("op") == "storage" and v.get("kind") != "memory": continue  # the servers it talks to are gone
        out.append(json.dumps(spoil(v, R.choice([.03, .15, .5]), job_kind(name, v) in SOFT), ensure_ascii=False))
    return out
def survives(cmd, lines):
    try: r = subprocess.run(cmd, input=("\n".join(lines) + "\n").encode("utf-8", "replace"), capture_output=True, cwd=ROOT, timeout=120, preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30)))
    except subprocess.TimeoutExpired: return "no answer in 120 s"
    if r.returncode in (0, 1) and b"blood trap" not in r.stderr: return None
    return f"exit {r.returncode}: " + r.stderr.decode(errors="replace")[:1500]
def culprit(cmd, lines):
    while len(lines) > 1:
        half = len(lines) // 2
        lines = lines[:half] if survives(cmd, lines[:half]) else lines[half:]
    return lines[0], survives(cmd, lines)
found = 0
for name, args in TOOLS.items():
    if sys.argv[3:] and not any(name.startswith(t) for t in sys.argv[3:]): continue
    with tempfile.TemporaryDirectory() as spy, tempfile.TemporaryDirectory() as keep:
        open(os.path.join(spy, "sitecustomize.py"), "w").write(SPY)
        args = [os.path.join(H, args[0]), *args[1:], str(SEED)]
        subprocess.run([sys.executable, *args], env={**os.environ, "PYTHONPATH": spy, "FUZZ_KEEP": keep, "N": "2"}, capture_output=True, cwd=ROOT)
        kept = [json.load(open(os.path.join(keep, f))) for f in sorted(os.listdir(keep))]
    lines_, bad, own, seen = 0, 0, 0, set()
    for job in kept:
        lines = [l for l in job["input"].split("\n") if l]
        for n in range(ROUNDS):
            spoiled = spoiled_lines(name, lines); lines_ += len(spoiled)
            for _ in range(30):  # after a line that ends the program, the others
                if not spoiled or not survives(job["cmd"], spoiled): break
                line, why = culprit(job["cmd"], spoiled); first = (why or "only together with others").split("\n")[0]
                if re.search(r" in diff\w*:|exit -9", first) or "memory" in first:  # the host's own mistake, not the library's
                    kind = job_kind(name, json.loads(line)); again = kind not in SOFT; SOFT.add(kind); own += 1
                    rest = [l for l in spoiled if job_kind(name, json.loads(l)) != kind]
                    spoiled = rest + (spoiled_lines(name, [l for l in lines if l[:1] == "{" and job_kind(name, json.loads(l)) == kind]) if again else []); continue
                spoiled.remove(line); bad += 1; where = re.sub(r":? (index|byte|at offset) .*| \d+ .*", "", first)
                if where not in seen: seen.add(where); print("--", name, os.path.basename(job["cmd"][0]), "\n  ", (why or first).replace("\n", "\n   ")[:900], "\n   input:", line[:1500], flush=True)
    found += bad
    print(f"{name}: {len(kept)} programs started, {lines_} spoiled lines, {bad} of them ended the program in {len(seen)} places" + (f"; {own} ended only the host" if own else ""), flush=True)
sys.exit(bool(found))
