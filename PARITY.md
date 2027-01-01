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

## Hand-written methods of the types (`types/extras.blood`)
| Python | Blood |
|---|---|
| `m.as_reply_parameters(quote="x")`, also of `InaccessibleMessage` | `m.as_reply_parameters(r#quote: .Some("x"))` |
| `m.as_ephemeral_message_parameters(callback_query_id="q")` | `m.as_ephemeral_message_parameters(callback_query_id: .Some("q"))` |
| `await m.send_copy(chat_id=1, parse_mode="HTML")` | `m.send_copy(.Id(1), parse_mode: .Some("HTML"))?.emit(bot)?` |
| `m.html_text`, `m.md_text`, `entity.extract_from(text)` | functions that can fail: `m.html_text()?` |
| `m.get_url(include_thread_id=True)`, `chat.shifted_id`, `.full_name`, `.url`, `.mention_html()` | the same names, called with `()` |
- `send_copy` returns `CopyRequest`, an enum of the 18 requests. It is a `TelegramMethod`, so `ctx.reply_with(..)` takes it too.
- Python's `TypeError`, `ValueError`, `UnicodeDecodeError`, `AttributeError` of this and the sections below are `aiogram.Error.Misuse` with the same text, unless a line here says otherwise.
- A reply keyboard given to the copy of a checklist is refused with another text (Python: pydantic's).
- `shifted_id` of a number too long for 64 bits is 0.

## utils: text_decorations, markdown, formatting, link
- `TextDecoration` is a trait; `html_decoration` is `text_decorations.HTML`, `markdown_decoration` is `MARKDOWN`, `d.unparse(text, entities)` is `unparse(d, text, entities)?`. `date_time` takes Unix seconds only.
- Kept from Python on purpose: an empty entity at offset 0 repeats the whole text, an unknown entity type is escaped twice, slices of `Text` count characters in strings but UTF-16 units elsewhere, `/` and `||` of plural forms follow Python and not C.
- `markdown.*` take a list of strings: `hbold(["a", "$n"], sep: ", ")`; Python calls `str()` on anything.
- `formatting`: the classes are functions that make a `Text`: `Bold("a", x)` is `bold(("a", x))`, with tuples of up to 12 parts. Parts are strings, integers and elements; an integer becomes a string at once, so `as_pretty_string` shows `'1'` and not `1`. `t + x` is `t.add(x)?`, `t[a:b]` is `t.slice(.Some(a), .Some(b))?`, `Cls.from_entities(..)` is `cls(Text.from_entities(..)?.into_body())`.
- `as_kwargs` and its variants return structs with the fields of the call. Python's free choice of key names isn't there: take the fields you need.
- Elements keep unknown parameters (`with_param`) but don't send them. `as_pretty_string` of a user has no unknown fields.
- `fmt` of numbered lists supports formats of integers except `e f g % n`, nested fields, `.attr` and `[item]`.
- `link`: query parameters are a list of pairs; the fragment is `fragment:`. The `parameter` of `create_channel_bot_link` works but gives no `DeprecationWarning`. `urljoin` doesn't refuse malformed IPv6 hosts.

## utils: keyboard, media_group, serialization
- Checks of Python for the types of buttons, rows and builders are done by the compiler. Methods change the builder and return nothing, so calls aren't chained. `copy()` is `duplicate()`, because Blood reserves `copy`.
- "Row ... is too long" shows the row as JSON, not as Python's `repr`.
- `from_markup` copies the buttons. In Python the builder and the markup share one list, so `row()` changes the markup too.
- `callback_data` takes a string: pack a `CallbackData` yourself. Markup options that aren't in the Bot API 10.5 can't be passed.
- `MediaGroupBuilder.add(type="photo", ..)` is `add(.Photo(..))`; animations, which Python lets through to an API error, don't fit.
- `deserialize_telegram_object` is `deserialize_method` for requests and `deserialize_object` for types, which needs the `prepare` function of the type. Dates given as a date or a delay are numbers there, not strings of digits.

## utils: web_app, web_app_signature, auth_widget
- They need the service `crypto.Crypto` (package `crypto`), which has no default layer. Provide an audited backend, such as `crypto.awslc`, in a program; the tests use `crypto.Unaudited`. A backend that fails is an error, never a "wrong signature".
- The service has no plain SHA-256, so the login widget hashes the token with `std.crypto.Sha256`, which is unaudited; the HMAC goes through the service.
- `parse_webapp_init_data` converts strings to numbers, flags and dates as pydantic does. Not supported: dates without a time zone, numbers beyond 64 bits, and a `loads` of your own. Its errors are `aiogram.Error.Decode` with other texts. Fractions of a second are cut off `auth_date`. New fields are in `extra`.
- Broken base64 in a signature fails as in Python 3.13.18; older Pythons stop reading at the padding.

## utils: i18n
- The locale of an update is in `ctx.data` instead of a context variable, so there is no global `gettext`: the `App` layer holds the `I18n`, runs a middleware in `around` and calls `i18n.gettext_in(ctx, "text")?`. `i18n.gettext("text")` uses `i18n.current_locale`. `get_i18n`/`I18n.context()` have no counterpart; using `gettext_in` without a middleware fails with the same text.
- `ctx.data["i18n"]` is a description of the `I18n` (`current_locale`, `default_locale`, `domain`, `path`, `available_locales`) and `ctx.data["i18n_middleware"]` the name of the middleware, not the objects. `ctx.data["aiogram_ctx_locale"]` is extra.
- A middleware of your own (`I18nMiddleware.get_locale`) is a call of `i18n.run(locale, mut ctx, next)`. `I18n` can't be subclassed; nothing in the framework calls `gettext` by itself, so wrap it in a function.
- `LazyProxy` is `LazyText`: call `.text(i18n)` or `.text_in(i18n, ctx)?` where the string is needed.
- Catalogues in UTF-8, ASCII and Latin-1 only. A plural form that divides by zero counts as a missing translation (Python raises at each lookup). Errors of a catalogue are `aiogram.Error.File`.
- Locales are resolved with tables made from Babel 2.19.0 (`tools/gen_locales.py`).

## utils: class_attrs_resolver, mixins, warnings: not ported
- `class_attrs_resolver` lists the attributes of a Python class at run time, for scenes; Blood has no such classes.
- `DataMixin` and `ContextInstanceMixin` add dict access and context variables to classes; `ctx.data` and the services do that here.
- `AiogramWarning` and `Recommendation` are categories for Python's `warnings`, which has no counterpart.

## How these sections were checked
`tools/diff_text.py [cases] [seed] [op ..]` sends random inputs through Python and the port (`diff_text/`), 22 kinds of them; `BREAK=1` spoils one answer of each kind to show that it is noticed. The signature check needs Python's `cryptography` (`PYLIB=dir`).
Texts of errors are compared too, except where only the failure is: pydantic's errors, all errors of `parse_webapp_init_data`, of loading catalogues and of format specifiers, and plural forms that divide by zero. The row in "too long" is masked. Catalogues whose plural form divides by zero aren't generated, and a `c` format that gives half of a surrogate pair is expected to fail.

Tests of `tests/test_utils` for these modules and of the hand-written methods are ported to `*_tests.blood`. Not ported: tests of `class_attrs_resolver` and `mixins`; of i18n those of `get_i18n`, of contexts of subclasses and of nested contexts; of the keyboard those of wrong types and of packing a `CallbackData`; and checks of Python signatures and object identity.
