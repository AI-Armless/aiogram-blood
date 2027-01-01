# Parity with aiogram 3.34.0

One section per module: what maps to what, and every difference. Filled in by whoever ports the module.

## types, methods, enums, client.bot (generated)
- All 428 types, 194 methods, 38 unions, 38 enums and 189 shortcuts are generated from the live Python models.
- Checked against Python by `tools/diff_api.py` (random objects: decode + encode of types, form fields of methods).
- `extra="allow"`: unknown fields of an update stay available in `ctx.raw`, but typed objects don't keep them.
- Enum members are constants (`aiogram.enums.ParseMode.HTML`) because the models store plain values (`use_enum_values`).
- `attach://` names are `file0`, `file1`, ... instead of random tokens.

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
- MongoDB was **never checked against a real mongod**: none could be installed here. Requests are compared byte for byte with those of
  pymongo 4.19.0 and motor 3.7.1, and logins, lost connections, elections and TLS are checked, on `tools/fake_mongo.py`, a server written for this.
  Run it against a real one before you rely on it.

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
- `MessageHandlerCommandMixin.command` is `ctx.get<filters.CommandObject>("command")`.
- Python quirks that are kept: `on.message.back()` actions never run (`wizard.back()` runs `leave`); with MongoDB `update_data({"a.b": 1})` writes a nested `{"a": {"b": 1}}`.
