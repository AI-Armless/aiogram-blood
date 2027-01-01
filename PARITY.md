# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference. Filled in by whoever ports the module.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.
- Reading is stricter than pydantic's lax mode (`tools/diff_invalid.py`): an integer field refuses `"5"`, `2.0` and `true`, a float field
  refuses `"5"` and `true`, a date must be an integer. Telegram sends none of these. Everything else Python refuses is refused, with one exception:
  an object decoded on its own (not through its union) isn't checked for the constant value of its `type`/`status`/`source` field.
- Python keeps unknown fields of an object nested in a request (`model_extra`) and sends them; here a request can only hold known fields.

## client (session, server, defaults, downloads, proxies, errors)
- `AiohttpSession` is `Session.Http` over the first-party HTTP client. `tools/diff_wire.py` makes the same calls from Python and from the port
  against one local server: forms, multipart parts, file bytes and error texts are equal, directly and through SOCKS4a, SOCKS5 (with and
  without login), HTTP CONNECT and a chain of two proxies. TLS was tried against api.telegram.org with the AWS-LC backend.
- Uploads are built in memory (Python streams them): the HTTP client of Blood 0.0.30 takes only a whole request body. Downloads are streamed.
- Request middlewares see the prepared request (method name, fields, files), not the typed method object.
- `BaseSession(json_loads, json_dumps)` has no counterpart: the JSON codec is fixed. `limit` is `ClientReactorConfig.max_conns_per_host`.
- `TelegramNetworkError.original` is the text of the error, without the token. Error class names of aiohttp appear only in `ClientResponseError`.
- Proxy credentials are sent as UTF-8 (Python: Latin-1), which differs only for non-ASCII logins.
- `Bot.me()` can't cache by itself because a `Bot` is an immutable value: `Bot.connected` makes the one `getMe` and keeps it; the dispatcher does this.
- `async with Bot(...)`, `Bot.context()`, `auto_close`: connections belong to the layer and are closed when its `provide` block ends.
