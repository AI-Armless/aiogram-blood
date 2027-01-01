"""Runs an original example against a server of our own, for e2e_bots.py, and says which lines of it never ran.

usage: EXAMPLES=DIR tools/e2e_python.py FILE SERVER [arguments of the example]
"""
import asyncio, importlib.util, inspect, logging, os, sys
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session import base as sessions
from aiogram.client.telegram import TelegramAPIServer


def run(path, base, *args):
    sessions.BaseSession.__init__.__defaults__ = (TelegramAPIServer.from_base(base), *sessions.BaseSession.__init__.__defaults__[1:])
    logging.basicConfig(level=logging.INFO)
    name = os.path.relpath(path, os.environ["EXAMPLES"])
    ran = trace_lines(os.environ["EXAMPLES"])
    sys.path.insert(0, os.path.dirname(path)); sys.argv = [path, *args]
    spec = importlib.util.spec_from_file_location("example", path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    main = getattr(m, "main", None)
    if main is None:  # only a router: give it a bot as the other examples do
        async def main():
            dp = Dispatcher(); dp.include_router(m.router)
            await dp.start_polling(Bot(os.environ["BOT_TOKEN"], default=DefaultBotProperties(parse_mode="HTML")))
    if name == "multibot.py":
        # `Bot(parse_mode=..)` is a TypeError since aiogram 3.7, so the original doesn't even start: pass what it means.
        init = Bot.__init__
        Bot.__init__ = lambda self, token, session=None, default=None, parse_mode=None: init(self, token, session, default or DefaultBotProperties(parse_mode=parse_mode))
    if name == "echo_bot_webhook_ssl.py": m.WEBHOOK_SSL_CERT, m.WEBHOOK_SSL_PRIV = os.environ["WEBHOOK_SSL_CERT"], os.environ["WEBHOOK_SSL_PRIV"]
    try:
        result = main()
        if inspect.iscoroutine(result): asyncio.run(result)
    finally:
        sys.settrace(None)
        for file in sorted({f for f, _ in ran}):
            for n, line in missed(file, {n for f, n in ran if f == file}): print(f"NEVER RUN {os.path.basename(file)}:{n}: {line.strip()}", flush=True)


def trace_lines(top):
    """Records the lines that run in files below `top`."""
    ran = set()
    def local(frame, event, _):
        ran.add((frame.f_code.co_filename, frame.f_lineno)); return local
    sys.settrace(lambda frame, event, arg: local(frame, event, arg) if frame.f_code.co_filename.startswith(top) else None)
    return ran


def missed(file, ran):
    """Lines inside functions of `file` that didn't run."""
    source = open(file).read(); todo = [compile(source, file, "exec")]; lines = set()
    while todo:
        code = todo.pop(); todo += [c for c in code.co_consts if hasattr(c, "co_lines")]
        if code.co_name != "<module>": lines |= {n for *_, n in code.co_lines() if n and n != code.co_firstlineno}
    text = source.splitlines()
    return [(n, text[n - 1]) for n in sorted(lines - ran) if not text[n - 1].lstrip().startswith(("class ", "@"))]


if __name__ == "__main__": run(*sys.argv[1:])
