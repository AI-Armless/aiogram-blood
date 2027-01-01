# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference that is known.

The reference is the released package 3.34.0. Changes made in the Python repository after the tag `v3.34.0` aren't here.

## Errors that end the program
In Python an `IndexError`, a `UnicodeDecodeError` or a division by zero in a handler is an exception: aiogram logs it, and polling goes on. In Blood an index
out of a list, a cut inside of a letter of several bytes, an integer overflow and a division by zero are traps: **they end the whole process** (exit code 101),
and no middleware or error handler sees them. So let a supervisor (systemd, Docker, Kubernetes) restart the bot, and use the forms that can fail (`get`, `std.num.parse_*`,
`floor_char_boundary`) for what users send. `tools/fuzz.py` and `tools/fuzz_webhook.py` look for inputs from outside that make the library itself trap. What they
still find is in the testing toolkit only, with numbers near 2^63.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- Shortcuts take the arguments of Python's in the same order (`tools/diff_shortcuts.py` compares the signatures, and the requests made with random
  arguments). Required ones are positional, optional ones are named: `query.answer(text: .Some("ok"))`. Extra `**kwargs` don't exist: change the
  returned request, or add fields as described below.
- Objects aren't bound to a bot: `.bot`, `.as_(bot)` and `await message.answer(..)` are `message.answer(..).emit(bot)?`, so "This method is not mounted to a any bot instance" can't happen.
  `UNSET_PARSE_MODE` and its like are `.Default`.
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.
- Updates, answers of Telegram and Web App data are read as pydantic reads them, with its conversions (`"5"`, `2.0`, `true` for an integer, dates as
  text, ...) and its error texts (not for a text that isn't JSON at all): the strict decoder comes first, and what it refuses goes through `types.validate` (table made by `tools/gen_validate.py`).
  For JSON of your own that is `types.model_validate<Message>("Message", json)?`; `std.json.decode<Message>` alone is strict. `tools/diff_invalid.py`
  compares converted objects and whole error texts. Refused although Python takes them: integers beyond 64 bits, `NaN` and infinities, and durations
  where a date or a delay may stand. Only `model_validate` checks the constant `type`/`status`/`source` field of an object that is read on its own;
  inside an update this concerns `refunded_payment.currency` alone.
- Python's request models take and send fields they don't know. Here `bot.build_request(..)?` gives the request, `fields.push(("new_field", v))` adds to it and
  `bot.send_request<R>(request)?` sends it; a method that is newer than this version goes the same way, with `std.json.Value` as `R` if it has no type yet.

## client (session, server, defaults, downloads, proxies, errors)
- `AiohttpSession` is `Session.Http` over the first-party HTTP client. `tools/diff_wire.py` makes the same calls from Python and from the port
  against one local server: forms, multipart parts, file bytes, URLs and redirects are equal, directly and through SOCKS4a, SOCKS5 (with and
  without login), HTTP CONNECT and a chain of two proxies; so are the classes and texts of its errors (a refusal, a missing file, a timeout). TLS was tried against api.telegram.org with the AWS-LC backend.
- JSON inside a form has the same values, but no spaces and no `\uXXXX` escapes, and `1e-7` stands for `1e-07`. A file name with control characters is sent (line breaks as `%0D` and `%0A`); aiohttp raises `ValueError`.
- Uploads are built in memory (Python streams them): the HTTP client of Blood 0.0.30 takes only a whole request body. Downloads are streamed.
- Request middlewares see the prepared request (method name, fields, files), not the typed method object. They are layers, so none can be added or removed while the program runs.
- `BaseSession(json_loads, json_dumps)` has no counterpart: the JSON codec is fixed. `limit` (100 connections in all) is `ClientReactorConfig.max_conns_per_host`: for each host, and unlimited by default.
- `http.ClientReactorConfig` refuses `http://` and private addresses unless it gets `allow_http` and `allow_private_ips`, and aiohttp takes both. This concerns a Bot API server of your own, and
  every `URLInputFile` with such an address. TLS trusts the certificates of the system, not those of `certifi`.
- URLs are written as yarl writes them (`%XX`, Punycode, `user:password@` as a header), but escapes that are there already stay as they are, and so does `..` in a path. Redirects are followed as aiohttp does, also to addresses with letters and spaces, up to nine in a row; the time limit counts
  for each of them, not for all.
- No `Accept-Encoding` is sent (aiohttp asks for gzip and deflate), and what a server compresses without being asked arrives compressed. Listing `http.Client.Decompress(max_bytes)` between the client and `Session.Http` gives both.
- Downloads: `download_file` and `download` give the bytes instead of a `BytesIO`; with a path they are `download_file_to` and `download_to`; in place of a file object of your own (and `seek`) `bot.stream_file` hands each
  chunk to a closure. `download` takes a `file_id`, not the object that has it. A file without `file_path` (too big for bots) is an `AssertionError` at once; Python asks for the path `None` and gets a 404.
- Not there: `raise_for_status=False` of `stream_content`, and `URLInputFile(bot=..)`: the session that sends a file also downloads it.
- Errors: `e.class_name()`, `e.to_text()` and `e.is_a("TelegramAPIError")` are `type(e).__name__`, `str(e)` and `isinstance`. An API error also has `label()`, `kind.url()` and the `fields` of
  its request. What aiohttp raises is `.Raised` with the class `ClientResponseError`, `ClientError` or `TimeoutError`; finer classes, such as `ClientConnectorError` or `ClientPayloadError`, are all `ClientError`. When a file can't be read during an
  upload, Python's `TelegramNetworkError` shows objects of aiohttp (`Connection<ConnectionKey(host=..)>`) behind its first words, and the port the reason.
- Other texts than Python's: a lost or refused connection (`HTTP Client says - POST <url>: connect: Connection refused` for `HTTP Client says - ClientConnectorError: Cannot connect to host ..`), too many redirects,
  and the reason of a `ClientDecodeError` for an answer that isn't JSON (pydantic's `Invalid JSON: ..`). `TelegramNetworkError.original` is missing, and `ClientDecodeError.original` is a text.
- Answers: `ok` without `result` is a `ClientDecodeError` (Python returns `None`). Bytes that aren't UTF-8 become `\ufffd` (Python: `UnicodeDecodeError`), and so does half of a surrogate pair in JSON, with which Python
  can't make a request. JSON nested more than 128 levels deep is refused; Python reads 200 levels of an answer and a few
  thousand of an update that came by webhook.
- Proxy credentials are sent as UTF-8 (Python: Latin-1), which differs only for non-ASCII logins.
- `Bot.me()` can't cache by itself because a `Bot` is an immutable value: `Bot.connected` makes the one `getMe` and keeps it. Polling does this at the start, a
  webhook at the first command that mentions the bot. A handler that calls `ctx.bot.me()` itself asks each time under a webhook, unless it passes `bot.connected()?` to `RequestHandler`.
- `async with Bot(...)`, `Bot.context()`, `auto_close`: connections belong to the layer and are closed when its `provide` block ends. Bots have no `==` and no hash: compare `bot.token()`.

## Hand-written methods of the types (`types/extras.blood`)
| Python | Blood |
|---|---|
| `m.as_reply_parameters(quote="x")`, also of `InaccessibleMessage` | `m.as_reply_parameters(r#quote: .Some("x"))` |
| `m.as_ephemeral_message_parameters(callback_query_id="q")` | `m.as_ephemeral_message_parameters(callback_query_id: .Some("q"))` |
| `await m.send_copy(chat_id=1, parse_mode="HTML")` | `m.send_copy(.Id(1), parse_mode: .Some("HTML"))?.emit(bot)?` |
| `m.html_text`, `m.md_text`, `entity.extract_from(text)` | functions that can fail: `m.html_text()?` |
| `m.get_url(include_thread_id=True)`, `chat.shifted_id`, `.full_name`, `.url`, `.mention_html()` | the same names, called with `()` |
- `send_copy` returns `CopyRequest`, an enum of the 18 requests. It is a `TelegramMethod`, so `ctx.reply_with(..)` takes it too.
- Exceptions have Python's class: `aiogram.Error.Raised { class: "ValueError", message, .. }`, here and in all sections below. `.Misuse` is Python's `assert` (`AssertionError`)
  or a mistake that only this port knows.
- A reply keyboard given to the copy of a checklist is refused with another text (Python: pydantic's).
- `shifted_id` of a number too long for 64 bits is 0.

## utils: text_decorations, markdown, formatting, link
- `TextDecoration` is a trait; `html_decoration` is `text_decorations.HTML`, `markdown_decoration` is `MARKDOWN`, `d.unparse(text, entities)` is `unparse(d, text, entities)?`. `date_time` takes Unix seconds only.
- Kept from Python on purpose: an empty entity at offset 0 repeats the whole text, an unknown entity type is escaped twice, slices of `Text` count characters in strings but UTF-16 units elsewhere, `/` and `||` of plural forms follow Python and not C.
- `markdown.*` take a list of strings: `hbold(["a", "$n"], sep: ", ")`; Python calls `str()` on anything.
- `formatting`: the classes are functions that make a `Text`: `Bold("a", x)` is `bold(("a", x))`, with tuples of up to 12 parts. Parts are strings, integers and elements; an integer becomes a string at once, so `as_pretty_string` shows `'1'` and not `1`. `t + x` is `t.add(x)?`, `t[a:b]` is `t.slice(.Some(a), .Some(b))?`, `Cls.from_entities(..)` is `cls(Text.from_entities(..)?.into_body())`.
- `as_kwargs` and its variants return structs with the fields of the call. Python's free choice of key names isn't there: take the fields you need.
- Elements keep unknown parameters (`with_param`) but don't send them. `as_pretty_string` of a user has no unknown fields.
- `link`: query parameters are a list of pairs; the fragment is `fragment:`. The `parameter` of `create_channel_bot_link` works but gives no `DeprecationWarning`. `urljoin` doesn't refuse malformed IPv6 hosts.

## utils: keyboard, media_group, serialization
- Checks of Python for the types of buttons, rows and builders are done by the compiler. Methods change the builder and return nothing, so calls aren't chained. `copy()` is `duplicate()`, because Blood reserves `copy`.
- "Row ... is too long" shows the row as JSON, not as Python's `repr`.
- `from_markup` copies the buttons. In Python the builder and the markup share one list, so `row()` changes the markup too.
- `callback_data` of `button(..)` and of the types is a string; a typed one goes through `builder.callback_button(Vote { .. }, text: "x")?` or, for a button alone,
  `filters.callback_button(Vote { .. }, InlineKeyboardButton { text: "x" })?`, which pack it. (One function for both would need two overlapping `impl`s, which Blood refuses.)
  Markup options that aren't in the Bot API 10.5 can't be passed.
- `MediaGroupBuilder.add(type="photo", ..)` is `add(.Photo(..))`; animations, which Python lets through to an API error, don't fit.
- `deserialize_telegram_object` is `deserialize_method` for requests and `deserialize_object` for types, which needs the `prepare` function of the type. Dates given as a date or a delay are numbers there, not strings of digits.

## utils: web_app, web_app_signature, auth_widget
- They need the service `crypto.Crypto` (package `crypto`), which has no default layer. Provide an audited backend, such as `crypto.awslc`, in a program; the tests use `crypto.Unaudited`. A backend that fails is an error, never a "wrong signature".
- The service has no plain SHA-256, so the login widget hashes the token with `std.crypto.Sha256`, which is unaudited; the HMAC goes through the service.
- `parse_webapp_init_data` converts as pydantic does and fails with `ValidationError` or `JSONDecodeError` and Python's text. A date without a time zone is taken as UTC (Python
  leaves it without one). Not supported: numbers beyond 64 bits and a `loads` of your own. Fractions of a second are cut off `auth_date`. New fields are in `extra`.
- Broken base64 in a signature fails as in Python 3.13.18; older Pythons stop reading at the padding.

## utils: i18n
- Python finds the `I18n` in a context variable. Here it is a service: `provide { i18n.Current.Of(i18n) } { .. }` is `with i18n.context():`, `i18n.Current.In(i18n, locale)` also
  chooses the locale, they nest, and every function that `needs { i18n.Current }` can call `gettext("text")`, `get_i18n()` and `lazy.now()`. Where Python raises
  `LookupError("I18n context is not set")`, such a program doesn't compile.
- A middleware (run in `around` of the `App` layer) leaves the locale of the update in `ctx.data`. A handler calls `i18n.gettext_in(ctx, "text")?`, or provides
  `i18n.Current.In(i18n, i18n.current_locale(ctx)?)` for what it calls: a middleware can't provide a service to the handlers behind it. `i18n.gettext("text")` uses `i18n.current_locale`.
- `ctx.data["i18n"]` is a description of the `I18n` (`current_locale`, `default_locale`, `domain`, `path`, `available_locales`) and `ctx.data["i18n_middleware"]` the name of the middleware, not the objects. `ctx.data["aiogram_ctx_locale"]` is extra.
- A middleware of your own (`I18nMiddleware.get_locale`) is a call of `i18n.run(locale, mut ctx, next)`. In place of a subclass of `I18n` with its own `gettext`, write a layer of `Current`.
- `LazyProxy` is `LazyText`: call `.now()`, `.text(i18n)` or `.text_in(i18n, ctx)?` where the string is needed.
- Catalogues in UTF-8, ASCII and Latin-1 only. A plural form that divides by zero counts as a missing translation (Python raises at each lookup).
- Locales are resolved with tables made from Babel 2.19.0 (`tools/gen_locales.py`).

## utils: class_attrs_resolver, mixins, warnings: not ported
- `class_attrs_resolver` lists the attributes of a Python class at run time, for scenes; Blood has no such classes.
- `DataMixin` and `ContextInstanceMixin` add dict access and context variables to classes; `ctx.data` and the services do that here.
- `AiogramWarning` and `Recommendation` are categories for Python's `warnings`, which has no counterpart.

## How these sections were checked
`tools/diff_text.py [cases] [seed] [op ..]` sends random inputs through Python and the port (`diff_text/`), 25 kinds of them (three are of the client: redaction of tokens, URLs, paths of a local server); `BREAK=1` spoils one answer of each kind to show that it is noticed. The signature check needs Python's `cryptography` (`PYLIB=dir`).
Classes and texts of errors are compared, except where only the class is: errors of loading catalogues, pydantic's errors outside of Web App data, and broken UTF-8. Plural forms that divide by zero are only known to fail. The row in "too long" is masked. Catalogues whose plural form divides by zero aren't generated, and a `c` format that gives half of a surrogate pair is expected to fail.

Tests of `tests/test_utils` for these modules and of the hand-written methods are ported to `*_tests.blood`. Not ported: tests of `class_attrs_resolver` and `mixins`; of the keyboard those of wrong types; and checks of Python signatures and object identity.

## testing: the data side (`aiogram/test/{world,blueprint,markup,rich,rejections,errors,flood,synthesis,calls,overrides,defaults}.py`)
Namespace `aiogram.testing` (`test` is a keyword), rejections in `aiogram.testing.rejections`. Files under `aiogram/src/testing/`:
`world`, `chats`, `members`, `rights`, `states`, `clock` (world.py), `blueprint`, `markup`, `rich`, `rejections`, `errors`, `flood`,
`synthesis`, `calls`, `overrides`; `schema` + generated `schema_data` replace walking the pydantic models (`tools/gen_testing.py`),
`text` + generated `unicode_data` are Python's `str.lower()`, `isdigit()` and letter classes (`tools/gen_testing_unicode.py`, run it with the venv's Python).

How it maps
- `World` is a plain owned value and can sit behind a `Mutex` (`shared_world_tests.blood` does it with a small fake session).
  Dicts of states are `Vec`s in insertion order. `world.chat(id)?` lends; `world.chat_at(id)?` gives the place to change `world.chats[c]`.
  The same pair exists for the other states; `chat.topics[0]` is always the General topic (`general_topic` in Python).
- `WorldLookupError`, `ApiRejection`, `SynthesisError`, `NoSuchCallError` are failures with Python's texts; `ValueError`/`TypeError` are `DeclarationError`.
- Blueprint `add_*` return ids (users, chats, connections, links, gifts) or places (topics, polls) instead of spec objects.
  `build()` reads the clock, `build_at(start)` doesn't. `UserSpec`, `CommunitySpec` and `BusinessConnectionSpec` are the state types.
- A method is the `aiogram.client.Request` a session receives. `decode_call<SendMessage>(request)` gives the typed method back.
- Synthesized results are JSON; `from_value<T>` types them. Types are spelled `Message`, `[Message]`, `@ChatMemberUnion`.
- `edit`-like functions take a closure: `chat.update_message(id) { m => m.text = .Some("new") }?`.

Differences
- Messages carry no bot, so `World.bind`, `bound_bot` and `ChatRegistry` have no counterpart; values can't be shared between
  two worlds (`mounting.py`: see the next section). Python refreshes `bot.me()` when `bot_group_privacy` changes; `env.bot()` and every update fed through an environment take it from the world.
- `World` has no `==`; the states have, and it minds the order of their lists.
- A request doesn't say whether a field was `None` or left out, so `decode_call` gives `.Default` for an unsent field with a bot default.
  Empty texts aren't sent, in Python too, but Python's fake sees them: their names are in `Request.empty`. Uploads read back as `attach://fileN`,
  see `uploaded_file`.
- The clock has nanoseconds, dates of the Bot API whole seconds, rounded as aiogram writes them. In Python a date made while the clock stands
  between two seconds keeps the fraction.
- Overrides: conditions are data (`where_contains`, `where_one_of`) or a name (`when`) that the caller of `take` runs, because a stored
  function can't be shared between tasks. `returns` takes what the method returns; anything else fails to decode. No `with` block: cancel the
  handle. An error's kind carries its `retry_after`, so Python's refusal of half-built exceptions can't happen.
  The refusal of an unknown field says `.when(name)` where Python says `.where(lambda call: ...)`. Python's overrides have no delays, so neither do these.
- `rejection_of` reads the text back and sees through `perturb`; Python remembers the exception object instead.
- The synthesizer also builds dates and unions inside an `Optional` or a list, where Python raises `SynthesisError` (31 to 35 fields hit in a run
  of `diff_world.py synth`; no method's result is among them). `RichTextUnion` is refused as in Python.
- `newest_match` has no "the predicate raised" report: a predicate returns a `bool`.
- A number of more than 4300 digits in a `tg://user?id=` link is no number; Python crashes with `ValueError` there. The same for a bot token that
  starts with a digit like `²`.
- `resolve_defaults` has no counterpart: `Bot.build_request` resolves defaults before the session sees the call.
- `RATE_LIMITED_METHODS` is a list by hand; `diff_world.py tables` compares it with Python's.

Checked against Python with `tools/diff_world.py PART CASES SEED` (host: workspace member `diff_world`), 0 differences in the last run of each:
markup, commands (bot command entities), modes (parse modes over whole calls), synth, passed (files), rich, world (random declarations and up to
149 steps, all answers and the whole state), rules (overrides), floods, named (rejections read back), tables.

Python tests that are not ported are listed at the end of the section on actors and the environment.

## testing: modeled methods, the fake session and the call path (`aiogram/test/{modeling,session,mounting}.py`, `handle_call` of `environment.py`)
Files: `environment` (`Environment`, `handle_call`, flood control, `advance_to`), `session` (`Env`, `Conditions`, `Session.Fake`, `Clock.OfWorld`),
`modeling` (which methods are modeled or recorded on purpose, dispatch, chats and dates) and by area `modeling_{rights,messages,media,chats,topics,stars,stickers,profile,polls}`.
All 132 methods of Python's `REGISTRY` are modeled, the same 43 are in `RECORD_ONLY`, every other method is synthesized.

How it maps
- The world sits in `Env`, a shareable service around a `Mutex`; the fake session and a test reach it with `Env.with { e => .. }`. A bot is the
  production `aiogram.Bot` over `Session.Fake`, and its answers pass the production `check_response`.
- A request arrives after aiogram prepared it, so `handle_call` resolves no defaults. `Request.empty` names the fields given as `""`.
- Scheduled events are data (`DueAction`) instead of closures. `advance_to(target)` stops at each one that causes an update and returns the update.
- `where(lambda ..)` is a name run by the `Conditions` service, and only sees the call.
- `WorldLookupError`, `SynthesisError` and `NoFileContentError` reach the bot's code as `Error.Raised` with that class name, never as an answer of Telegram.

`mounting.py` guaranteed that (1) shortcuts work on everything the world stores or returns, (2) the world never holds the caller's objects, nor the
caller the world's, and (3) a second bot doesn't take over stored messages. In the port (2) and (3) hold by construction: values are copied and carry no
bot. For (1) the bot is passed explicitly: `SendMessage.emit(message.answer("hi"), bot)`. Lost with it: a returned message `is` the stored one in Python,
here it is an equal copy that later changes of the world don't reach.

Differences
- The hint about an undeclared chat spells the port's functions.
- A delay (`.In(duration)`) is a date before the session sees it. It counts from the world's clock only under `Clock.OfWorld`, in whole seconds: a delay
  with a fraction may end one second apart from Python, which rounds down. The call log holds the date.
- `subscription_period` as a duration is recognised as "now + 30 days".
- `sendVideo.start_timestamp` isn't carried into the stored video. Python carries it only when given as a `datetime`.
- Dates after the year 9999 work; Python raises `OverflowError`.
- Python lets a test close a session and ask whether it is closed (`FakeTelegramSession.closed`); a layer has no such state.

As in Python: sending a gift to `@name` is an error of the fake, `offset` and `limit` of star transactions and gifts are ignored, inline messages aren't
modeled, and the rights of a business connection aren't checked.

Checked against Python with `tools/diff_modeling.py LIVES SEED CALLS` (host: workspace member `diff_modeling`): random blueprints, options and scenes, then
random calls of all methods; after each step the result or exact refusal, the recorded call and the whole world are compared. `TABLE=1` prints how often
each method succeeded and was refused, `BREAK=1` spoils an answer. Left out: `editMessageChecklist` with an `inline_message_id` (no such field), arguments
pydantic refuses (`not built` in the output), `where` conditions and `returns` (they are in `diff_world.py rules`), downloads, and ending a delay between
two seconds. `MESSAGE_NOT_FOUND` can't be caused by a call and never fired.

Python tests of these methods that act through a user or a handler are in `aiogram.testing.toolkit_tests`. Tests that are not ported are listed at the end
of the next section.

## testing: actors, environment, routes, waiting (`aiogram/test/{actors,environment,waiting,routing,plugin}.py`)
Files: `toolkit` (the guide, `BotTestEnvironment`, `FakeTelegram`, `build_environment`), `feeding` (`feed`, `trigger`, routes and assertions, `advance_time`), `additions` (adding to
a running world, declared answers, states), `routes` (`RouteRecord`, `App.Recorded`), `bench` (`UnderTest`), `waiting`, `background`, `deep_links`, `actors` and `actors_{messages,chats,events}`.

| Python | Blood |
|---|---|
| fixtures `bot_env`, `bot_blueprint`, `bot_env_*`, `bot_dispatcher` | layer `FakeTelegram` and `build_environment(mut blueprint, ..)` with one option for each fixture |
| fixtures `bot_user`, `bot_chat` | `env.bot_user()`, `env.bot_chat()?` |
| `env.chat(x)` is the live state | `env.chat(id)?` is a copy, as are `env.member`, `topic`, `last_message`; `env.world { w => }` changes things |
| specs, states, actors or ids name a user, chat, topic | ids |
| `await actor.send("hi")` is the handler's result, or `Withheld` | `Delivery { outcome, withheld }` with `update()?`, `is_handled()` |
| `send(.., fields={..}, **data)` | `send_with(.Some("hi"), data: ..) { m => m.photo = .. }`; the same for `edit_with`, `guest_message_with`, `inline_query_with` |
| `promote(can_pin_messages=True)` | `promote(["can_pin_messages"])` |
| `env.on(SendMessage, chat_id=1).raises(..)`, `with env.blocked(chat)` | `env.declare(on<SendMessage>().field("chat_id", 1)?.raises(..))`, `env.while_blocked(chat) { }` |
| `chat.wait_for_message(..)`, `topic...`, `receiver=` | `env.wait_for_message(.Chat(id) / .Topic {..} / .Ephemeral {..}, "what") { m => }` |
| `env.last_route`, `all_routes`, `assert_handled_by` returns the record | `env.last_route()`, `all_routes()`; the record is `handled_by(name)?`, the assertions return nothing |
| looptime | `FakeTelegram.Simulated`: tasks and sleeps in simulated time |
| `WorldLookupError`, `WaitTimeoutError`, `AssertionError`, `ValueError`, ... | `aiogram.Error.Raised` with that class name; also written to stderr, as `blood test` shows only the type of an error that leaves a test |

Differences
- One environment for each `provide`. `build_environment` replaces the one before, with its states; a handle of the old one then acts in the new one. Two at once need two `provide`s.
- `in_` can't fail: a wrong binding is told by the first method used.
- Handlers can't reach the environment, so there are no updates fed from inside a handler. `env.schedule(moment, function)` is missing: what falls due is data, polls above all.
- A trigger belongs to the handle its closure gets; Python follows the context variable, tasks included.
- `RouteRecord.handler` is the name the handler is registered by, without a module. On the way to the handler the key `aiogram_testing_route` of `ctx.data` is visible to filters
  and outer middlewares. An outer middleware of the dispatcher that the program registered runs before the recorder, as in Python.
- A predicate returns a `bool`, so nothing reports that it raised; an error of `wait_for`'s closure leaves the wait as in Python. Every wait has a description or a default one; names of
  functions can't be shown. A predicate can't be a coroutine, so none can block.
- Background tasks: a `scope` owns its tasks in Blood, so a handler can't leave one behind. A test puts those it forks into `BackgroundTasks`, which `wait_for_background_tasks` and `drain`
  take. Cancelling gives nothing back: `drain` can't tell what a task failed with while it was being cancelled, and has no timeout, as the scope waits for it.
- `Withheld.reason` and the hints spell the port's functions (`deliver: false`, `rights: .Some(..)`).
- An entity list set to `.Some([])` keeps a command unmarked; `None` in Python's `fields` can't be told from not setting the field.
- `follow_deep_link`: a URL that Python's `urlsplit` raises `ValueError` for (`http://[`) isn't a Telegram link here.
- What Python's environment has for its own use isn't a method here: `adopt`, `as_views`, `dispose`, `fail`, `rate_clock`, `resolve_addressing`, `synthesis_context`; so is `raise_api_error`. A refusal of your own is
  `env.declare(on<SendMessage>().raises(..))`.
- Nothing like `pytest_assertrepr_compare`: `assert a == b` shows both sides, and `chat.describe_messages()` lists a chat.

Checked against Python with `tools/diff_actors.py LIVES SEED ACTS` (host: `diff_modeling.actors.main`): the same small bot on both sides, whose handlers do what a script in `data` says (calls, states,
failures, skipping, cancelling), random blueprints and options, then random acts of all 46 methods of an actor mixed with calls of the bot, changes of the world, fed updates, triggers, waits, blocks and time.
After each step it compares the updates the bot got (whole JSON), what the act gave or its exact refusal, the route records and the whole world. `TABLE=1` counts each method, `BREAK=1` spoils one value,
`KINDS=file` lists the refusals met. Last run: seeds 61 to 68, 2000 lives with 119774 acts, 0 differ. After merging the closed gaps again 400 lives (seeds 81, 82): 0 differ. Actors succeeded 51766 times (3312 of these withheld from the bot) and were refused 29573 times.
Every method succeeded and was refused (succeeded/refused): add_bot 1040/26, add_chat_to_community 261/763, boost 822/239, chat 1081/22, chosen_inline_result 781/229, click 3867/3603, close_general_topic 444/602,
close_topic 197/857, create_topic 1053/1129, delete_business_messages 779/260, delete_topic 224/872, demote 713/337, disable_business_connection 808/267,
edit 1696/1459, enable_business_connection 781/233, follow_deep_link 1337/3887, guest_message 912/146, hide_general_topic 428/640, inline_query 815/243,
join 1914/246, leave 1858/243, manage_bot 1023/22, pay 1695/476, poll_update 887/178, pre_checkout_query 815/234, promote 1894/244, purchase_paid_media 772/250,
react 1879/165, reaction_count 1063/32, remove_boost 832/229, remove_bot 1011/27, remove_chat_from_community 248/768, reopen_general_topic 431/593,
reopen_topic 218/852, reply 1823/157, request_join 955/126, send 7490/2089, set_topics 138/980, shared_widget_query 856/226, shipping_query 833/222, state 1029/18,
stop_message_generation 849/156, unhide_general_topic 436/602, update_subscription 773/283, vote 1167/4104, widget_query 838/237.
Earlier runs found three mistakes of the port, all fixed: states with FSM turned off, `wait_for_message_in([])`, and `deleteBusinessMessages` with two messages of one id (after 3500 clean lives).
All refusals of `actors.py` were met but one, a business connection with an ephemeral command, which a test covers. Not compared: waits that succeed by another task, background tasks, and
`advance_time` with failing handlers; tests cover them.

Python tests without a counterpart, by file of `tests/test_testing/` (the others are ported, often several in one; that was checked by reading, not by a tool):
- pytest: `test_plugin.py` (`TestAssertionReporting`, `TestImportGraph`, `TestPluginDiscovery`, `test_environment_is_disposed_after_the_test`, `.._when_the_test_fails`), `test_all_routes.py` (`TestPluginCheck`),
  `test_sleep_scaling_recipe.py` (the clock is a service, so there is nothing to patch)
- The identity and binding of objects, and disposal: all of `test_mounting.py`; `test_triggers.py` (`test_an_edit_still_copies_a_value_from_another_environment`, `test_a_value_bound_to_another_environment_is_still_copied`,
  both `.._naming_.._keep_sharing_it`); `test_environment.py` (`test_a_fed_update_arrives_mounted_and_uncopied`, `test_an_actor_built_update_is_fed_without_a_copy`, `test_env_chat_resolves_the_same_chat_twice`);
  `test_session.py` (`test_a_handler_receives_the_world_s_own_message`, `test_session_tracks_open_state`, `TestDisposal`); `test_fake_api_alignment.py` (`TestChatRegistryRecipe`); `test_route_diagnostics.py` (`TestInstrumentationIsUndone`);
  `test_other_actors.py` (`test_a_world_without_a_bot_has_nothing_to_refresh`); `test_integration.py` (`test_module_level_router_can_be_reused`: routers are values, so nothing like `detach_router` is needed);
  tests of binding in `test_modeling.py`, `test_message_methods.py`, `test_topics.py`, `test_overrides.py`
- Updates fed from a handler: `test_route_diagnostics.py` (`test_a_nested_feed_still_shadows_and_restores`, `test_a_nested_error_handler_does_not_rewrite_the_outer_record`, `test_a_second_environment_fed_from_a_handler_opens_its_own_scope`)
- Functions scheduled by a test: `test_time.py` (`test_an_event_scheduled_during_an_advance_fires_within_it`); naive datetimes don't exist here
- Predicates that raise, are coroutines or have no description: `test_waiting.py` (`TestAPredicateThatRaises`, `TestBroadcastTimeoutReportsARaisingPredicate`, `test_async_predicate_is_awaited`,
  `test_a_blocking_async_predicate_is_bound_by_the_timeout`, `test_timeout_without_a_description_identifies_the_predicate`, `test_a_predicate_without_a_name_falls_back_to_its_repr`, `test_a_raising_predicate_is_reported_for_a_topic_too`,
  `test_the_lambda_advice_survives_a_watch`, `test_without_a_description_it_names_the_predicate`, `test_a_predicate_that_raises_counts_as_no_match`), `test_ephemeral_messages.py` (`test_a_timeout_names_each_message_the_predicate_raised_on`)
- Specs and states accepted beside ids: `test_waiting.py` (`TestTheWaitFamilySpeaksOneVocabulary` except for two views and a topic, `TestThePlayersListIsTheVocabularyToo` except for the example), `test_overrides.py`
  (`test_a_block_accepts_a_declaration_rather_than_an_id`), `test_topics.py` (`test_topic_accepts_spec_state_and_id`), `test_user_topic_actions.py` (`test_a_topic_is_named_three_ways`), `test_fsm_keys.py` (`test_chat_state_is_accepted_as_the_chat`), `test_runtime_additions.py` (`TestOneDeclaration`, `test_a_spec_names_the_user_too`),
  `test_topic_creators.py` (the actor's half of `test_an_actor_or_an_id_names_the_creator_too`)
- Tasks found in the event loop: `test_task_pruning.py`; `test_environment.py` (`TestDrain`: the tests of protected tasks, task factories, the caller, disposal, and slow or failing cancellation);
  `test_wait_for_background_tasks.py` (`TestWhichTasksAreTheBots`, the tests of outsiders, child tasks, retrieved failures and tasks spawned while waiting); `test_actor_alignment.py` (`TestDrain`, first two)
- Python itself: `test_raises_validation.py` (an error's kind carries its fields), `test_errors.py` (`TestThePublicSurface`), `test_rejections.py` (`test_only_this_package_builds_a_rejection_from_a_literal`, `test_the_documentation_dates_the_sources`)

## filters, magic_filter, flags, payload, deep_linking, chat_member
Files: `filters/*`, `magic/*`, `dispatcher/flags.blood`, `utils/{payload,deep_linking,chat_member}.blood`. Checked against Python by
`tools/diff_filters.py` (host `diff_filters/`, tables from `tools/gen_magic.py`). Mistakes Python raises for while a filter is built (bad regular
expression, no commands, no states) can't fail inside `App.routes`: every check of such a filter fails with the error, and `Filter.problem` tells it beforehand.
`Error.Raised { class, message, bases, data }` stands for any Python exception without its own variant; `data` are the attributes a magic filter sees on it.

| Python | Blood |
|---|---|
| `F.a.b == 1`, `&`, `\|`, `~`, `[0]`, `[...]`, `[F.x]`, `+` ... | methods of `magic.F`, table in `magic/magic.blood` |
| `F.text.func(f)`, `.cast(f)` | `.func("name")`, `.cast_with("name")`, run by `App.magic`; `.cast(.Int)` and other built-in ones |
| `Command("a", re.compile("b"))`, `CommandStart(..)` | `filters.command`, `commands`, `command_regexp`, `Command.new`, `command_start` |
| `StateFilter(None, "*", Form, Form.age)` | `StateFilter.new([.Unset, .Name("*"), .Group(names), .State(s)])` |
| `LEFT >> (MEMBER \| +RESTRICTED)`, `<<`, `~` | `LEFT.to(MEMBER.or(RESTRICTED.plus()))`, `came_from`, `inverted()` |
| `class Vote(CallbackData, prefix="vote")` | `@derive(filters.CallbackData) @filters.CallbackData(prefix: "vote")`; `pack`, `unpack<T>`, `callback_data<T>(rule)`, `unpacked<T>(ctx)` |
| `@flags.rate_limit(5)`, `check_flags` | `flags.flag("rate_limit", 5i64)` given to `register`, `flags.check_flags` |

Differences of `F`
- No functions inside a filter, only names: a stored `fn` isn't `Shareable` in Blood, and routers are shared between tasks.
- Integer literals need a type (`5i64`), lists too (`[1i64, 2]`).
- Integers are `i64`: a larger result is an `OverflowError`, never a wrong number. A text or list repeated or padded beyond 100 MB is a `MemoryError`. JSON integers beyond `i64` become floats.
- Ported: every operator, `%` with all its formats, `str()`, `repr` and `format` of all values and Telegram objects, arithmetic of dates and time spans, the methods of `str`, `bytes`,
  `list`, `dict`, `set`, `date`, `time`, `datetime`, `timedelta` and matches, and `mention_html`/`mention_markdown`. `magic.format_text(template, args)` is `str.format` for your own use.
- `F.ilter(..)`, which makes a function for the `filter()` of Python, and the operator `@`, which no value of Telegram has, are missing.
- These are errors (`NotImplementedError`), not silent rejections: complex powers, the text of an iterator or of a method, and methods that make a request or a URL (`F.answer()`, `F.get_url()`).
- A method that changes a list, dictionary or set (`append`, `pop`, `update`, ..) works on a copy: its result is right, but a later step doesn't see the change in the event.
- `is_`/`is_not` are exact for `None`, `True`, `False` and the integers CPython shares (-5..256); anything else is never the same object.
- JSON of unknown type (`ctx.data`, `F.resolve`) is an `AttrDict` at any depth; Python's nested dicts have no attributes.
- Results reach `ctx.data` as JSON: dates as Unix time, objects as they came, matches as `magic.Match`, sets and tuples as lists.
- `MagicData` sees what Python's does: `bot`, `bots`, `dispatcher`, `event_router`, `handler`, `state`, `raw_state`, `fsm_storage`, `event_context`, .. An attribute of these that isn't plain data
  (an observer, a session, a method that waits) is a `NotImplementedError`. `event_isolation` isn't in Python's data either.
- An exception of an error event has its text, `message`, `label`, `url`, `method` (its name and the fields that were sent), `retry_after`, `migrate_to_chat_id`, `errno`, `strerror`, `filename` and the `data` of
  your own `.Raised`. `args` is a `NotImplementedError`.

Regular expressions (`F.regexp`, commands, exception messages)
- Python's syntax is translated for the PCRE engine of `regex`. Refused: conditional groups `(?(1)a|b)` and `\N{..}`. Lookbehinds of varying width are accepted, Python refuses them.
  Ignoring case, a group reference takes `İ` and `i` for different letters; Python takes them for one.
- `\w` and `\d` know Unicode 16, Python 3.13 has 15.1: only characters unassigned there differ. The methods of `str` use tables made from Python 3.13.18 itself.
- A search beyond the engine's work limit is a `RuntimeError`; Python would go on.
- `lastindex` is worked out from the positions of the groups; repeated groups that end at the same place could differ.

Other filters
- `Command`: in the flag `commands` is a `CommandInfo`, not the filter.
- `CallbackData`: integers are `i64`; `Decimal` is Blood's 96-bit one (no exponent form, no `-0`) and a float for the rule; a `UUID` is its text there; `Fraction` isn't
  supported. Enums match by their text, or as an integer like `IntEnum`; a plain Python `Enum` with integer values can be packed but never unpacked.
- `ExceptionTypeFilter` takes class names.
- `ChatMemberUpdatedFilter`: a group drops equal markers; Python drops the same object only, which shows in `str()` alone.
- `"$filter"` is `str(filter)`, without the addresses and modules that Python shows; `StateFilter` shows a group as its states, and `ChatMemberUpdatedFilter` shows what it asks for.
- `or_f`, `and_f` take two filters; `.Or([..])` and `.And([..])` take any number.

Links: a bot without a username is an error, Python links to `t.me/None`. An encoder is used by calling `encode_payload_with` first. Payloads are decoded as Python 3.13.18 does (`=` inside is skipped).
`ChatMemberAdapter` is `parse_chat_member`; the tuples `ADMINS`, `USERS`, `MEMBERS`, `NOT_MEMBERS` are the functions `is_admin`, `is_user`, `is_member_type`, `is_not_member_type`.
Flag names may start with an underscore.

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
| `raise SkipHandler()`, `raise CancelHandler()` | `fail aiogram.skip()`, `fail aiogram.cancel()` in any handler, filter, middleware or function they call; handlers and middlewares can also return `.Skip` and `.Cancel` |
| `router.observers["my-event"] = TelegramEventObserver(..)`, `propagate_event("my-event", event)` | `router.observe("my-event") { mut o => o.register("name") }`, `router.propagate_custom_event("my-event", event, mut ctx)`; the handler reads `ctx.event_as<T>()?` |
| `raise MyError("text")` | `fail aiogram.raised("MyError", "text", ["ValueError"])`; the list names its base classes, for `ExceptionTypeFilter` |
| `logging` loggers | `std.Log` with the logger's name as target (`aiogram.loggers`) |

Checked: `tools/diff_dispatch.py` runs random router trees (root filters, and/or/not, outer and inner middlewares that go on, stop, raise,
swallow, run twice or replace `data`, every handler result, exceptions of many classes, nested routers, event types of one's own, error observers, magic filters over the data, the dispatcher's own observer, FSM strategies, invalid and
unknown updates, callbacks, event contexts, IP filters) in both and compares every step with the data seen there. `tools/check_live.py` checks real
processes: SIGTERM and SIGINT, 20 waiting requests at once, graceful and cancelling shutdown.

Differences
- `dispatcher`, `bots`, `bot`, `event_update`, `event_router`, `handler`, `state`, `raw_state`, `event_context` are fields of `Context`, not entries of
  `data` that other data could override. `ctx.dispatcher` describes the dispatcher (`name`, `fsm`, `workflow_data`); `ctx.fsm_of(..)` is `dispatcher.fsm.get_context(..)`, and a
  handler that wants to feed an update needs the `Dispatcher` itself from its own layer.
- Values in `data` are JSON, so they are copied from level to level; a list that a handler changes doesn't change for the middleware around it.
  Exactly as in Python, what a middleware adds is seen by the other middlewares of its chain. A middleware that replaces `ctx.update` or `ctx.bot` puts them back itself.
- Without an equivalent: `parent_router`, `chain_head`, `chain_tail`
  (including a router moves it, so it can't be attached twice or in a circle), `include_routers(a, b)` (call `include_router` for each), decorators, sync callbacks, inspection of keyword arguments
  (so no `UnsupportedKeywordArgument`).
- Updates in log lines are JSON, not `repr`; records have no traceback. An update that can't be read gives Python's log line (number of errors, kind and path of the first) and its error event.
- The warnings about an unknown update type and a slow webhook are log records, once per dispatcher or queue.
- Polling ends with everything it started. Without `tasks_shutdown_timeout` the updates still being handled are cancelled after the shutdown callbacks,
  as `run_polling` does in Python; `start_polling` of Python leaves them running. Cancelling stops sleeps, network and channels (`std.tasks`), not busy code or `std.time.sleep`.
- `ctx.stop_polling()` works once the update is handled; in Python the handler waits for the end inside the call. A stop is noticed within 50 ms.
- Handlers run on threads: about 250 at once on a small machine (`std.tasks.Tasks.carrier_limit`), more wait for their turn. Each bot takes one.
- `close_bot_session` is gone: a session closes with its layer. An update is decoded twice (to check the batch, and in its own task).
- Webhook: the `http` package doesn't tell the peer's address, so the IP filter needs `X-Forwarded-For` from a proxy and refuses requests without it.
  Requests that wait for handlers take `ServeOptions.workers`; one too many gets 503 and Telegram repeats it (aiohttp has no limit). Files in a response are
  read into memory first. Startup callbacks get a bot, so a server with token paths only needs `ServeOptions.bots` if it has such callbacks.
  `{name:regex}` in paths and a custom `json_loads` don't exist. The bodies of 404, 405 and 413 have other words.
- `ChatActionSender.run` takes a body that doesn't fail (`{ try work() }?`); a failed request is logged as an error of `aiogram.utils.chat_action`.
- Backoff jitter has the same distribution, not the same numbers.

Python tests without a counterpart: `test_handler.py` on callables, coroutines and signatures; attaching routers twice, in a circle or of a wrong type;
overriding `dispatcher` through `data`; custom `json_loads`; closing sessions of `TokenBasedRequestHandler`;
the 30 updates of `test_listen_update` are covered by the random updates of `diff_dispatch.py`.

## fsm, handlers
| Python | Blood |
|---|---|
| `State`, `StatesGroup`, `any_state`, `default_state` | `fsm.State`, `fsm.StatesGroup.new("Form", ["age"]).with_child(..)`, `fsm.any_state()`, `.None` of `Option<State>` |
| `FSMContext` (`state: FSMContext`) | `fsm.FSMContext`; `ctx.fsm()?` in a handler |
| `MemoryStorage`, `RedisStorage`, `PyMongoStorage` and `MongoStorage` | `Storage.Memory`, `Storage.Redis(pool, options)`, `Storage.Mongo(client, options)` |
| `RedisStorage.from_url`, `PyMongoStorage.from_url` | `Storage.RedisUrl(url, options)`, `Storage.MongoUrl(url, options)` |
| `key_builder=`, `json_dumps=`, `json_loads=` of your own | a layer of the service `fsm.RecordFormat` with `Storage.RedisWith`, `Storage.MongoWith`, `EventIsolation.RedisWith` |
| `SimpleEventIsolation`, `RedisEventIsolation`, `storage.create_isolation()` | `EventIsolation.Simple`, `EventIsolation.Redis(pool, options)` on the pool of the storage |
| `class Quiz(Scene, state="quiz")`, `@on.message(..)`, `@on.message.enter()` | `Scene.new("Quiz", state: ..)`, `s.on("message", "handler", [..])`, `s.on_enter("message", "handler")` |
| `SceneRegistry(dp).add(Quiz)` | `App.Scenes(SceneRegistry.new([quiz()])?)` listed after the program's own `App` layer |
| `self.wizard.goto(X)`, `scenes.enter(X)` | `fsm.wizard.goto(mut ctx, "x")?`, `fsm.scenes.enter(mut ctx, "x")?` |
| `self.from_user`, `self.callback_data`, `self.exception_name`, .. of class based handlers | methods of `Context`: `ctx.from_user()`, `ctx.callback_data()?`, `ctx.exception_name()?` |

Checked against Python 3.34.0:
- `tools/diff_fsm.py [cases] [seed]`: key builder, strategies, `json.dumps`, groups of states, URLs, BSON, random storage programs (memory,
  Redis, MongoDB), Redis locks. Redis is a **real server** (7.0.15, also over TLS): answers, stored bytes, and for locks the commands sent.
- `tools/diff_scene.py [programs] [seed]`: random scene classes and programs through Python's `Dispatcher` and the port.
- MongoDB: `tools/diff_mongo.py` uses a **real server** (mongod 8.0.16): random programs through Python and the port (answers and stored documents
  are equal), logins, TLS, and a replica set whose primary steps down or is killed while the port writes (12000 steps each, none lost).
  `tools/diff_fsm.py` also compares the requests byte for byte with those of pymongo 4.19.0 and motor 3.7.1 on `tools/fake_mongo.py`. Older versions of
  MongoDB, sharding and hosted services such as Atlas weren't tried.

Differences:
- Data is JSON (`std.json.Value`), so `Storage.Memory` can't keep arbitrary objects, `DataNotDictLikeError` can't happen, and values are copied
  whole: in Python, changing a nested list you got from `MemoryStorage` changes the stored one too.
- Custom builders and JSON functions are a service, not parameters, because stored functions can't be shared between threads.
- `EventIsolation.Simple` forgets a lock nobody uses; Python keeps every one (it has a TODO about it). Waiting ends with `CancelledError` when the task is cancelled.
- Redis: `unix://` sockets and `ssl_*` options that weaken TLS are refused. `NaN` and `Infinity` inside JSON that Python wrote can't be read.
  A connection the server closed while it was idle is replaced by trying the command again, where redis-py looks at the socket first.
- MongoDB: only SCRAM-SHA-256 (not SCRAM-SHA-1, X.509, LDAP, AWS); no `mongodb+srv://`, unix sockets, compression, sessions or retryable writes
  (a command is repeated after a dropped idle connection or an election instead); reads go to the primary; `w=0` is refused. A password with characters that
  Unicode normalization would change is refused, because Blood has no NFKC. BSON types without a JSON form are read as `{"$date": ..}`, `{"$oid": ..}`,
  `{"$bson": ..}` and are written back unchanged.
- Scenes are values and handlers are names, so attributes that a scene's handlers share on `self` go into `ctx.data` or the state. `SceneRegistry` always
  serves the whole dispatcher, not one router, and there is one per program. Actions run through the program's `App`, so a layer whose handlers move between
  scenes wraps them in `provide { App.Mine } { .. }` (see `fsm/scene.blood`).
- The state filter of a scene is a `.Custom` filter that `App.Scenes` answers, not `filters.StateFilter`.
- `on.message.enter(filters)` (deprecated, the filters are ignored) doesn't take filters. `ObserverDecorator.leave/enter/exit/back`, which make an
  `ActionContainer` nothing uses, aren't ported.
- `MessageHandlerCommandMixin.command` is `ctx.command()?`, or `ctx.get<filters.CommandObject>("command")`.
- Python quirks that are kept: `on.message.back()` actions never run (`wizard.back()` runs `leave`); with MongoDB `update_data({"a.b": 1})` writes a nested `{"a": {"b": 1}}`.

## examples
All of `examples/` is in the package `examples/bots`, one file or directory each; `finite_state_machine.py` is `form.blood`, `echo_bot.py` is `echo.blood`.
`tools/e2e_bots.py` runs each original and its port against one local Bot API server with the same conversation and compares requests, uploaded files, responses, the
updates that count as handled, log lines of the example and the exit. A talk fails if Python did less than it says, left an update unfinished or didn't run a line
of its example. `BREAK=1` spoils every recorded value in turn.

| Python | Blood |
|---|---|
| `web.run_app(app, ssl_context=..)` | `webhook.serve_app(dp, handlers, options, .Some(Certificate.load(cert, key)?))` with a layer of `tls.Tls` |
| `app.router.add_get(..)` beside the webhook | a layer of the service `webhook.Routes`, served by `webhook.serve_app` |
| two dispatchers in one `web.Application` | one dispatcher: an `App` layer over another one, with a router for each group of bots (`multibot.blood`) |
| `wizard.retake(step=1)` | `wizard.retake(mut ctx, aiogram.data("step", 1u64))?` |

Repaired, because the originals don't do what they say; the comparison repairs the originals in the same way (`REPAIRS`):
- `multibot.py` passes `parse_mode` to `Bot` and ends with a `TypeError`.
- `scene.py`: "Cancel" and "Back" never work, because scenes try their own handlers before those of their base. The port asks for the other order.
- `web_app/handlers.py`: `~F.message.via_bot` lets everything through, because a message has no `message`; the port has `via_bot`.

Differences
- HTTPS is TLS 1.3 only, and the `tls` package refuses a self-signed certificate that is its own authority, which is what `openssl req -x509` makes
  by default: add `-addext basicConstraints=critical,CA:FALSE`. Not tried with Telegram itself.
- Messages without a text where the example expects one: Python fails on `None` in `html.quote` or `casefold`, the ports take it for an empty text or no match.
- `/age` takes ASCII digits up to 64 bits. A form of the Web App without `_auth` gets 401 instead of 500. `without_dispatcher` ends with 1 or 2 as the original does, but prints no traceback.
- `stars_invoice`: "out of stock" can't be reached in either, because the filter lets only `demo` in; so this answer wasn't compared.
