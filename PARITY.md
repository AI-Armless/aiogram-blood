# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference. Filled in by whoever ports the module.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.

## filters, magic_filter, flags, payload, deep_linking, chat_member
Files: `filters/*`, `magic/*`, `dispatcher/flags.blood`, `utils/{payload,deep_linking,chat_member}.blood`. Checked against Python by
`tools/diff_filters.py` (host `diff_filters/`, tables from `tools/gen_magic.py`). Mistakes Python raises for while a filter is built (bad regular
expression, no commands, no states) can't fail inside `App.routes`: every check of such a filter fails with the error, and `Filter.problem` tells it beforehand.
`Error.Raised { class, message, bases }` stands for any Python exception without its own variant.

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
- These are errors (`NotImplementedError`), not silent rejections: `"%" formatting`, `str()` of a Telegram object or a match, complex powers, a timedelta times or divided by a
  number, methods of Telegram objects (`F.from_user.mention_html()`), a method without a call (`F.text.lower`, truthy in Python), and `str.encode/expandtabs/format/format_map/isidentifier/translate/maketrans`,
  list methods that change it, `dict.pop/popitem/setdefault/update/copy/clear/fromkeys`, set methods, and `datetime` methods other than `timestamp`, `isoformat`, `weekday`, `isoweekday`.
- Ported methods: all others of `str`; `count`, `index`, `copy` of lists; `get`, `keys`, `values`, `items` of dicts; `group`, `groups`, `groupdict`, `start`, `end`, `span` of matches; `total_seconds`.
- `is_`/`is_not` are exact for `None`, `True`, `False` and the integers CPython shares (-5..256); anything else is never the same object.
- JSON of unknown type (`ctx.data`, `F.resolve`) is an `AttrDict` at any depth; Python's nested dicts have no attributes.
- Results reach `ctx.data` as JSON: dates as Unix time, objects as they came, matches as `magic.Match`, sets and tuples as lists.
- In `MagicData` `bot` has only `id`, `event_router` only `name`, `handler` only `flags`; `state`, `bots`, `dispatcher`, `fsm_storage` and `event_isolation` are missing.
- An exception of an error event has its text, `message`, `retry_after` and `migrate_to_chat_id`; other attributes (`method`, `label`, `url`) are missing.
- Not wired: `F.html_text` and `F.md_text` are a `NotImplementedError` until `message_text` in `magic/value.blood` (marked `MERGE`) calls the text decorations.

Regular expressions (`F.regexp`, commands, exception messages)
- Python's syntax is translated for the PCRE engine of `regex`. Refused: conditional groups `(?(1)a|b)` and `\N{..}`. Lookbehinds of varying width are accepted, Python refuses them.
- `\w` and `\d` know Unicode 16, Python 3.13 has 15.1: only characters unassigned there differ. The methods of `str` use tables made from Python 3.13.18 itself.
- A search beyond the engine's work limit is a `RuntimeError`; Python would go on.
- `lastindex` is worked out from the positions of the groups; repeated groups that end at the same place could differ.

Other filters
- `Command`: in the flag `commands` is a `CommandInfo`, not the filter.
- `CallbackData`: integers are `i64`; `Decimal` is Blood's 96-bit one (no exponent form, no `-0`) and a float for the rule; a `UUID` is its text there; `Fraction` isn't
  supported. Enums match by their text, or as an integer like `IntEnum`; a plain Python `Enum` with integer values can be packed but never unpacked.
- `ExceptionTypeFilter` takes class names.
- `ChatMemberUpdatedFilter`: a group drops equal markers; Python drops the same object only, which shows in `str()` alone.
- `str(filter)` (Python's `Command('start', prefix='/', ..)`) is missing; only markers, groups and transitions have a text.
- `or_f`, `and_f` take two filters; `.Or([..])` and `.And([..])` take any number.

Links: a bot without a username is an error, Python links to `t.me/None`. An encoder is used by calling `encode_payload_with` first. Payloads are decoded as Python 3.13.18 does (`=` inside is skipped).
`ChatMemberAdapter` is `parse_chat_member`; the tuples `ADMINS`, `USERS`, `MEMBERS`, `NOT_MEMBERS` are the functions `is_admin`, `is_user`, `is_member_type`, `is_not_member_type`.
Flag names may start with an underscore.
