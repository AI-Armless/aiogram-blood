"""The same bot and updates as diffhost/src/bench.blood, in Python. usage: bench.py FILE ROUNDS"""
import asyncio, json, sys, time
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.base import BaseSession
from aiogram.filters import CommandStart
A = '{"ok":true,"result":{"message_id":7,"date":1700000000,"chat":{"id":42,"type":"private","first_name":"A"},"from":{"id":5,"is_bot":true,"first_name":"B"},"text":"hi"}}'
class S(BaseSession):
    async def close(self): pass
    async def stream_content(self, *a, **k): yield b""
    async def make_request(self, bot, method, timeout=None):
        for k, v in method.model_dump(warnings=False).items(): self.prepare_value(v, bot=bot, files={})
        return self.check_response(bot, method, 200, A if method.__api_method__ == "sendMessage" else '{"ok":true,"result":true}').result
dp, child = Dispatcher(), Router()
@dp.message(CommandStart())
async def start(m): await m.answer("start")
@dp.message(F.text.lower() == "hello")
async def hello(m): await m.answer("hello")
@child.callback_query(F.data.startswith("tap:"))
async def tap(c): await c.answer()
@child.message(F.text)
async def echo(m): await m.answer("echo")
dp.include_router(child)
async def main():
    bot = Bot("42:TEST", session=S()); lines = open(sys.argv[1]).read().split("\n"); n = 0; t = time.perf_counter()
    from aiogram.dispatcher.event.bases import UNHANDLED
    for _ in range(int(sys.argv[2])):
        for l in lines: n += (await dp.feed_raw_update(bot, json.loads(l))) is not UNHANDLED
    print(n, "handled,", round(n / (time.perf_counter() - t)), "updates/s")
asyncio.run(main())
