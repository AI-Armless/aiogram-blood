# aiogram-blood

[![CI](https://github.com/AI-Armless/aiogram-blood/actions/workflows/ci.yml/badge.svg)](https://github.com/AI-Armless/aiogram-blood/actions/workflows/ci.yml)
[![aiogram 3.34.0](https://img.shields.io/badge/aiogram-3.34.0-2CA5E0)](https://github.com/aiogram/aiogram/tree/v3.34.0)
[![Telegram Bot API 10.5](https://img.shields.io/badge/Telegram%20Bot%20API-10.5-2CA5E0?logo=telegram)](https://core.telegram.org/bots/api)
[![Blood 0.0.30](https://img.shields.io/badge/Blood-0.0.30-B3001B)](https://blood-lang.org)
[![Status: experimental](https://img.shields.io/badge/status-experimental-orange)](#project-status)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**English** | [Русский](README.ru.md)

A port of [aiogram](https://github.com/aiogram/aiogram), the Python framework for Telegram bots, to the
[Blood](https://blood-lang.org) language. It follows aiogram's names, defaults and behaviour, and is compared with the original on random
inputs; known differences are listed in [PARITY.md](PARITY.md). A bot compiles to a single executable of about 8 MB.

> [!WARNING]
> Experimental. Blood is pre-alpha and its authors promise breaking changes before 1.0. This port has never served a production bot.
> Read [Project status](#project-status) first.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Use it in your project](#use-it-in-your-project)
- [Testing your bot](#testing-your-bot)
- [Coming from Python](#coming-from-python)
- [Examples](#examples)
- [Performance](#performance)
- [Project status](#project-status)
- [Documentation](#documentation)
- [Development](#development)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)

## Features

- **The whole Bot API 10.5**: 428 types, 194 methods and 189 shortcuts such as `message.answer`, generated from aiogram's own models.
- **Routing**: nested routers, filters, magic filters (`F`), middlewares, flags, error handlers.
- **Finite state machine**: states, strategies and scenes, stored in memory, Redis or MongoDB.
- **Long polling and webhooks**, several bots in one program, proxies, a Bot API server of your own.
- **Utilities**: keyboard builders, text formatting, callback data, deep links, i18n, chat actions, Web App validation.
- **A testing toolkit**: a fake Telegram in memory, where users write, press buttons, join and pay.

## Requirements

- [Blood](https://blood-lang.org) **0.0.30** and what it needs, such as Clang 16 or newer on Linux x86-64.
- Linux x86-64 is the only platform this port was tested on.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.30
export PATH="$HOME/.blood/bin:$PATH"
```

## Quick start

Get a token from [@BotFather](https://t.me/BotFather) and run the echo bot:

```sh
git clone https://github.com/AI-Armless/aiogram-blood
cd aiogram-blood
BOT_TOKEN="123456:your-token" blood run bots.echo.main
```

## Use it in your project

`package.blood`:

```blood
Package {
    name: "mybot"
    version: "0.1.0"
    src: "src"
    entry: "mybot.main"
    deps: [
        Dep {
            name: "aiogram"
            source: .Git { url: "https://github.com/AI-Armless/aiogram-blood", tag: "v3.34.0-alpha.1", path: "aiogram" }
            caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio]
        }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "log", source: .Blood, caps: [.Clock, .Fs, .Stdio, .Tty, .Env] }
        Dep { name: "tls.awslc", source: .Blood, caps: [.Fs, .Random], allow_ffi: true }
    ]
    grants: [
        Grant { via: ["aiogram", "pg"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["aiogram", "redis"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["aiogram", "tls"], source: .Blood, caps: [.Fs] }
        Grant { via: ["aiogram", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
    ]
}
```

`src/main.blood`:

```blood
namespace mybot

layer App.Echo: aiogram.App needs { aiogram.client.Session, std.sys.Clock } {
    fn routes(mut dp: aiogram.Router) {
        dp.message.register("start", [aiogram.filters.command_start()])
        dp.message.register("echo")
    }
    fn handle(name: str, mut ctx: aiogram.Context) -> aiogram.Outcome fails { aiogram.Error } {
        let message = ctx.message()?
        match name {
            "start" => { let _ = message.answer("Hello!").emit(ctx.bot)? },
            "echo" => { let _ = message.send_copy(.Id(message.chat.id))?.emit(ctx.bot)? },
            _ => fail aiogram.unknown(name),
        }
        .Done
    }
}

pub fn main() -> u8 needs { std.sys.Env } {
    provide {
        std.sys.Host, std.tasks.PoolTasks, std.Log.Null, log.Stderr(log.Stderr.Config {}),
        tls.awslc.Sys, tls.awslc.Live, http.DnsLookup, http.Client.Reactor(http.ClientReactorConfig {}),
        aiogram.Live, App.Echo,
    } {
        let bot = aiogram.Bot.new(std.sys.Env.var("BOT_TOKEN") ?? "") catch { e => return aiogram.exit_code(.Err(e)) }
        aiogram.exit_code(try aiogram.Dispatcher.new().run_polling([bot]))
    }
}
```

Lock the dependencies, then run the bot or build the executable:

```sh
blood pkg lock
BOT_TOKEN="123456:your-token" blood run mybot.main
blood build mybot.main -o mybot
```

Handlers are registered by name, and `handle` turns a name into a call: a Blood value can't hold a function that talks to the network.
`aiogram.Live` is HTTP plus state in memory. Name other layers in its place, for example `aiogram.fsm.Storage.RedisUrl(..)`.

## Testing your bot

The bot under test is the one you run. Only Telegram is replaced. `src/main_tests.blood`:

```blood
namespace mybot.tests

test "the bot greets, and repeats what it is told" {
    provide { std.sys.Clock.Test, aiogram.testing.FakeTelegram, mybot.App.Echo } {
        let blueprint = aiogram.testing.Blueprint.new()
        let alice = blueprint.add_user("Alice")?
        let env = aiogram.testing.build_environment(mut blueprint)?

        env.user(alice).send("/start")?
        assert env.last_text(alice)? == "Hello!"

        env.user(alice).send("How are you?")?
        assert env.last_text(alice)? == "How are you?"
    }
}
```

```sh
blood test mybot
```

The full guide is at the top of [`toolkit.blood`](aiogram/src/testing/toolkit.blood).

## Coming from Python

| Python | Blood |
|---|---|
| `@router.message(Command("help"))` | `router.message.register("help", [aiogram.filters.command("help")])` |
| `F.text == "hi"` | `.Magic(aiogram.magic.F.path("text").eq("hi"))` |
| `await message.answer("x", parse_mode="HTML")` | `message.answer("x", parse_mode: .Value("HTML")).emit(ctx.bot)?` |
| `await bot.send_message(chat_id=1, text="x")` | `ctx.bot.send_message(chat_id: .Some(.Id(1)), text: "x")?` |
| `if message.from_user:` | `if aiogram.types.peek(message.from_user) is .Some(user) { .. }` |
| `await state.set_state(Form.name)` | `ctx.fsm()?.set_state(.Some(form().state("name")?))?` |
| a middleware class | `router.message.outer_middleware("log")` and `App.around` |
| `raise SkipHandler()` | `fail aiogram.skip()` |
| `RedisStorage.from_url(url)` | the layer `aiogram.fsm.Storage.RedisUrl(url, aiogram.fsm.RedisOptions {})` |

[PARITY.md](PARITY.md) has the full list, module by module, with every known difference.

## Examples

All 15 examples of the aiogram repository are in [`examples/bots`](examples/bots/src). Run one with `blood run bots.<name>.main`:

| Example | Shows |
|---|---|
| [`echo`](examples/bots/src/echo.blood) | the smallest bot |
| [`form`](examples/bots/src/form.blood) | a dialog with states |
| [`scene`](examples/bots/src/scene.blood), [`quiz_scene`](examples/bots/src/quiz_scene.blood) | scenes |
| [`error_handling`](examples/bots/src/error_handling.blood) | error handlers |
| [`own_filter`](examples/bots/src/own_filter.blood), [`context_addition_from_filter`](examples/bots/src/context_addition_from_filter.blood) | filters of your own |
| [`echo_bot_webhook`](examples/bots/src/echo_bot_webhook.blood), [`echo_bot_webhook_ssl`](examples/bots/src/echo_bot_webhook_ssl.blood) | webhooks |
| [`multibot`](examples/bots/src/multibot.blood) | many bots in one program |
| [`web_app`](examples/bots/src/web_app) | a Telegram Web App |
| [`stars_invoice`](examples/bots/src/stars_invoice.blood) | payments in Telegram Stars |
| [`multi_file_bot`](examples/bots/src/multi_file_bot), [`specify_updates`](examples/bots/src/specify_updates.blood), [`without_dispatcher`](examples/bots/src/without_dispatcher.blood) | structure, allowed updates, the bare client |

## Performance

An echo bot polling a local Bot API server on a machine with two cores ([`tools/soak.py`](tools/soak.py)):

| | Updates per second | Memory |
|---|---|---|
| aiogram-blood | about 4300, limited by the test server | 36 MB after 2 million updates |
| aiogram 3.34.0 on Python 3.13 | about 1450 | 173 MB |

It is one synthetic test. Measure your own bot before you draw conclusions.

## Project status

**What was checked.** The same random inputs go through Python aiogram and through the port, and the answers are compared: decoding, requests,
filters, routing, states and the testing toolkit. The last full run found no differences. All 15 examples make the same requests as their
originals, 739 tests pass, and the storages were tried on real Redis and MongoDB 8 servers. With a real token the echo bot connects to Telegram and
polls it, and a few calls got the expected answers and errors.

**What was not.** Conversations with real people, and production traffic.

**What to know before you rely on it:**

- An index out of range, a division by zero or a cut inside of a UTF-8 character **ends the whole process**, not one handler. Run the bot under
  systemd, Docker or another supervisor that restarts it.
- Uploaded files are built in memory.
- MongoDB works with SCRAM-SHA-256 logins only, without `mongodb+srv://` addresses.
- The IP filter of the webhook needs `X-Forwarded-For` from a reverse proxy.
- For TLS use `tls.awslc` (AWS-LC), as above: Blood's own cryptography isn't audited.

## Documentation

- [PARITY.md](PARITY.md): what maps to what, and all known differences from Python.
- [DESIGN.md](DESIGN.md): how the port is built, and why.
- `blood show --docs aiogram.Router` prints the documentation of a name.
- The [aiogram documentation](https://docs.aiogram.dev) explains the concepts, which are the same.

## Development

| Path | |
|---|---|
| `aiogram/` | the library |
| `examples/bots/` | the examples |
| `tools/`, `diff*/` | code generators and the comparison with Python |

```sh
blood check
blood test aiogram
```

To compare the port with Python aiogram (needs `redis-server`; `MONGOD` is optional):

```sh
python -m venv venv && venv/bin/pip install "aiogram[redis,mongo,i18n,proxy]==3.34.0" pyyaml
git clone --depth 1 --branch v3.34.0 https://github.com/aiogram/aiogram ../aiogram-python
PYTHON=venv/bin/python EXAMPLES=../aiogram-python/examples MONGOD=/path/to/mongod tools/verify.sh
```

Each `tools/diff_*.py` also runs on its own and says at its top what it compares. With `BREAK=1` a tool spoils the port's answers and must
notice it. `tools/fuzz.py` and `tools/fuzz_webhook.py` look for inputs that crash the port.

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) tells how to set up, test and compare with Python.

## Security

Report vulnerabilities privately, as [SECURITY.md](SECURITY.md) describes, not in a public issue.

## License

[MIT](LICENSE), the license of aiogram. aiogram is © Alex Root Junior and its contributors.

This is an unofficial port. It isn't affiliated with the aiogram project, Telegram or the authors of Blood.
