# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference. Filled in by whoever ports the module.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.

## dispatcher, routers, webhook, chat_action, callback_answer, backoff
| Python | Blood |
|---|---|
| `Dispatcher(storage=.., fsm_strategy=.., **data)` | `Dispatcher.new(DispatcherOptions { name, fsm: FsmConfig {..}, data })`; storage and isolation are the provided services |
| `dp.update.outer_middleware(..)`, `dp["key"]` | `dp.update.outer_middleware("name")`, `dp.put("key", v)` / `dp.get<T>("key")` after `Dispatcher.new` |
| `feed_update`, `feed_raw_update`, `silent_call_request` | same names; an exception is the outcome `.Failed`, `.Skip` or `.Cancel` |
| `feed_webhook_update(bot, update, _timeout=55)` | `dp.with_webhook_queue() { q => q.feed(bot, text, data, timeout) }`, or `webhook.serve` |
| `start_polling`, `run_polling`, `stop_polling` | same names; in a handler `ctx.stop_polling()` |
| `SimpleRequestHandler`, `TokenBasedRequestHandler`, `setup_application` + `web.run_app` | `webhook.RequestHandler.simple` / `.token_based`, `webhook.serve` |
| `ip_filter_middleware` | `ServeOptions.ip_filter`, or the layer `webhook.App.IPFilter` |
| `async with ChatActionSender.typing(..)`, `ChatActionMiddleware` | `ChatActionSender.typing(id).run(bot) { .. }`, `chat_action_middleware(mut ctx, next)` |
| `CallbackAnswerMiddleware(..)`, `callback_answer.text = ..` | `CallbackAnswerMiddleware {..}.run(mut ctx, next)`, `ctx.edit_callback_answer() { mut a => a.set_text(..)? }?` |
| `logging` loggers | `std.Log` with the logger's name as target (`aiogram.loggers`) |

Checked: `tools/diff_dispatch.py` runs random router trees (root filters, and/or/not, outer and inner middlewares that go on, stop, raise,
swallow, run twice or replace `data`, every handler result, nested routers, error observers, the dispatcher's own observer, FSM strategies, invalid and
unknown updates, callbacks, event contexts, IP filters) in both and compares every step with the data seen there. `tools/check_live.py` checks real
processes: SIGTERM and SIGINT, 20 waiting requests at once, graceful and cancelling shutdown.

Differences
- `dispatcher`, `bots`, `bot`, `event_update`, `event_router`, `handler`, `state`, `raw_state`, `event_context` are fields of `Context`, not entries of
  `data` that other data could override. Handlers don't get `dispatcher` and `bots`; lifecycle callbacks get `bots`.
- Values in `data` are JSON, so they are copied from level to level; a list that a handler changes doesn't change for the middleware around it.
  Exactly as in Python, what a middleware adds is seen by the other middlewares of its chain. A middleware that replaces `ctx.update` or `ctx.bot` puts them back itself.
- A filter can't raise `SkipHandler` or `CancelHandler`; middlewares and handlers return `.Skip` and `.Cancel`.
- Not ported: observers for event types of one's own (`router.observers["custom-event"]`). Without an equivalent: `parent_router`, `chain_head`, `chain_tail`
  (including a router moves it, so it can't be attached twice or in a circle), decorators, sync callbacks, inspection of keyword arguments.
- An update that can't be read: the log names the first field only and always counts 1 error (pydantic counts all and gives the path). What is
  "validated" is up to the strict decoder of the types. Updates in log lines are JSON, not `repr`; records have no traceback; `.Misuse` is called `RuntimeError`.
- The warnings about an unknown update type and a slow webhook are log records, once per dispatcher or queue.
- Polling ends with everything it started. Without `tasks_shutdown_timeout` the updates still being handled are cancelled after the shutdown callbacks,
  as `run_polling` does in Python; `start_polling` of Python leaves them running. Cancelling stops sleeps, network and channels (`std.tasks`), not busy code or `std.time.sleep`.
- `ctx.stop_polling()` works once the update is handled; in Python the handler waits for the end inside the call. A stop is noticed within 50 ms.
- Handlers run on threads: about 250 at once on a small machine (`std.tasks.Tasks.carrier_limit`), more wait for their turn. Each bot takes one.
- `close_bot_session` is gone: a session closes with its layer. An update is decoded twice (to check the batch, and in its own task).
- Webhook: the `http` package doesn't tell the peer's address, so the IP filter needs `X-Forwarded-For` from a proxy and refuses requests without it.
  Requests that wait for handlers take `ServeOptions.workers`; one too many gets 503 and Telegram repeats it (aiohttp has no limit). Files in a response are
  read into memory first. Startup callbacks get a bot, so a server with token paths only needs `ServeOptions.bots` if it has such callbacks.
  `{name:regex}` in paths and a custom `json_loads` don't exist.
- `ChatActionSender.run` takes a body that doesn't fail (`{ try work() }?`); a failed request is logged as an error of `aiogram.utils.chat_action`.
- Backoff jitter has the same distribution, not the same numbers.

Python tests without a counterpart: `test_handler.py` on callables, coroutines and signatures; attaching routers twice, in a circle or of a wrong type;
`test_custom_evenv_nested_router`; overriding `dispatcher` through `data`; custom `json_loads`; closing sessions of `TokenBasedRequestHandler`;
the 30 updates of `test_listen_update` are covered by the random updates of `diff_dispatch.py`.
