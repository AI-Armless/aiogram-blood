# aiogram-blood

[![CI](https://github.com/AI-Armless/aiogram-blood/actions/workflows/ci.yml/badge.svg)](https://github.com/AI-Armless/aiogram-blood/actions/workflows/ci.yml)
[![aiogram 3.34.0](https://img.shields.io/badge/aiogram-3.34.0-2CA5E0)](https://github.com/aiogram/aiogram/tree/v3.34.0)
[![Telegram Bot API 10.5](https://img.shields.io/badge/Telegram%20Bot%20API-10.5-2CA5E0?logo=telegram)](https://core.telegram.org/bots/api)
[![Blood 0.0.30](https://img.shields.io/badge/Blood-0.0.30-B3001B)](https://blood-lang.org)
[![Статус: эксперимент](https://img.shields.io/badge/%D1%81%D1%82%D0%B0%D1%82%D1%83%D1%81-%D1%8D%D0%BA%D1%81%D0%BF%D0%B5%D1%80%D0%B8%D0%BC%D0%B5%D0%BD%D1%82-orange)](#состояние-проекта)
[![Лицензия: MIT](https://img.shields.io/badge/%D0%BB%D0%B8%D1%86%D0%B5%D0%BD%D0%B7%D0%B8%D1%8F-MIT-green)](LICENSE)

[English](README.md) | **Русский**

Порт [aiogram](https://github.com/aiogram/aiogram), фреймворка для Telegram-ботов на Python, на язык [Blood](https://blood-lang.org).
Порт повторяет имена, значения по умолчанию и поведение aiogram и сверяется с оригиналом на случайных данных; известные отличия
перечислены в [PARITY.md](PARITY.md). Бот собирается в один исполняемый файл примерно на 8 МБ.

> [!WARNING]
> Это эксперимент. Blood — pre-alpha, авторы обещают ломать совместимость до версии 1.0. В проде порт ещё не работал.
> Сначала прочитайте раздел [Состояние проекта](#состояние-проекта).

## Содержание

- [Возможности](#возможности)
- [Требования](#требования)
- [Быстрый старт](#быстрый-старт)
- [Свой проект](#свой-проект)
- [Тесты бота](#тесты-бота)
- [После Python](#после-python)
- [Примеры](#примеры)
- [Скорость](#скорость)
- [Состояние проекта](#состояние-проекта)
- [Документация](#документация)
- [Разработка](#разработка)
- [Участие](#участие)
- [Безопасность](#безопасность)
- [Лицензия](#лицензия)

## Возможности

- **Весь Bot API 10.5**: 428 типов, 194 метода и 189 сокращений вроде `message.answer`, созданных по моделям самого aiogram.
- **Маршрутизация**: вложенные роутеры, фильтры, магические фильтры (`F`), middleware, флаги, обработчики ошибок.
- **Конечные автоматы**: состояния, стратегии и сцены; хранение в памяти, Redis или MongoDB.
- **Long polling и вебхуки**, несколько ботов в одной программе, прокси, свой сервер Bot API.
- **Утилиты**: сборка клавиатур, форматирование текста, callback data, deep links, i18n, статусы «печатает», проверка Web App.
- **Набор для тестов**: поддельный Telegram в памяти, где пользователи пишут, нажимают кнопки, вступают в чаты и платят.

## Требования

- [Blood](https://blood-lang.org) **0.0.30** и то, что нужно ему самому, например Clang 16 или новее на Linux x86-64.
- Порт проверялся только на Linux x86-64.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh -s -- --version 0.0.30
export PATH="$HOME/.blood/bin:$PATH"
```

## Быстрый старт

Получите токен у [@BotFather](https://t.me/BotFather) и запустите эхо-бота:

```sh
git clone https://github.com/AI-Armless/aiogram-blood
cd aiogram-blood
BOT_TOKEN="123456:ваш-токен" blood run bots.echo.main
```

## Свой проект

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

Зафиксируйте зависимости, затем запустите бота или соберите исполняемый файл:

```sh
blood pkg lock
BOT_TOKEN="123456:ваш-токен" blood run mybot.main
blood build mybot.main -o mybot
```

Хендлеры регистрируются по имени, а `handle` превращает имя в вызов: функцию, которая ходит в сеть, в Blood нельзя положить в переменную.
`aiogram.Live` — это HTTP и хранение состояний в памяти. Вместо него можно назвать другие слои, например `aiogram.fsm.Storage.RedisUrl(..)`.

## Тесты бота

Проверяется тот же бот, что и запускается, подменён только Telegram. `src/main_tests.blood`:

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

Полное руководство — в начале файла [`toolkit.blood`](aiogram/src/testing/toolkit.blood) (на английском).

## После Python

| Python | Blood |
|---|---|
| `@router.message(Command("help"))` | `router.message.register("help", [aiogram.filters.command("help")])` |
| `F.text == "hi"` | `.Magic(aiogram.magic.F.path("text").eq("hi"))` |
| `await message.answer("x", parse_mode="HTML")` | `message.answer("x", parse_mode: .Value("HTML")).emit(ctx.bot)?` |
| `await bot.send_message(chat_id=1, text="x")` | `ctx.bot.send_message(chat_id: .Some(.Id(1)), text: "x")?` |
| `if message.from_user:` | `if aiogram.types.peek(message.from_user) is .Some(user) { .. }` |
| `await state.set_state(Form.name)` | `ctx.fsm()?.set_state(.Some(form().state("name")?))?` |
| класс middleware | `router.message.outer_middleware("log")` и `App.around` |
| `raise SkipHandler()` | `fail aiogram.skip()` |
| `RedisStorage.from_url(url)` | слой `aiogram.fsm.Storage.RedisUrl(url, aiogram.fsm.RedisOptions {})` |

Полный список по модулям и все известные отличия — в [PARITY.md](PARITY.md) (на английском).

## Примеры

Все 15 примеров из репозитория aiogram лежат в [`examples/bots`](examples/bots/src). Запуск: `blood run bots.<имя>.main`.

| Пример | Что показывает |
|---|---|
| [`echo`](examples/bots/src/echo.blood) | самый маленький бот |
| [`form`](examples/bots/src/form.blood) | диалог с состояниями |
| [`scene`](examples/bots/src/scene.blood), [`quiz_scene`](examples/bots/src/quiz_scene.blood) | сцены |
| [`error_handling`](examples/bots/src/error_handling.blood) | обработка ошибок |
| [`own_filter`](examples/bots/src/own_filter.blood), [`context_addition_from_filter`](examples/bots/src/context_addition_from_filter.blood) | свои фильтры |
| [`echo_bot_webhook`](examples/bots/src/echo_bot_webhook.blood), [`echo_bot_webhook_ssl`](examples/bots/src/echo_bot_webhook_ssl.blood) | вебхуки |
| [`multibot`](examples/bots/src/multibot.blood) | много ботов в одной программе |
| [`web_app`](examples/bots/src/web_app) | Telegram Web App |
| [`stars_invoice`](examples/bots/src/stars_invoice.blood) | оплата в Telegram Stars |
| [`multi_file_bot`](examples/bots/src/multi_file_bot), [`specify_updates`](examples/bots/src/specify_updates.blood), [`without_dispatcher`](examples/bots/src/without_dispatcher.blood) | структура, выбор обновлений, клиент без диспетчера |

## Скорость

Эхо-бот опрашивает локальный сервер Bot API на машине с двумя ядрами ([`tools/soak.py`](tools/soak.py)):

| | Обновлений в секунду | Память |
|---|---|---|
| aiogram-blood | около 4300, дальше не успевал тестовый сервер | 36 МБ после 2 млн обновлений |
| aiogram 3.34.0 на Python 3.13 | около 1450 | 173 МБ |

Это один синтетический тест. Прежде чем делать выводы, измерьте своего бота.

## Состояние проекта

**Что проверено.** Одни и те же случайные данные проходят через Python aiogram и через порт, ответы сравниваются: разбор, запросы, фильтры,
маршрутизация, состояния и набор для тестов. Последний полный прогон расхождений не нашёл. Все 15 примеров отправляют те же запросы, что и
оригиналы, 739 тестов проходят, хранилища проверены на настоящих серверах Redis и MongoDB 8. С настоящим токеном эхо-бот
обработал сообщения живого человека, а несколько вызовов вернули ожидаемые ответы и ошибки.

**Что не проверено.** Долгая работа с настоящим Telegram и реальная нагрузка.

**Что нужно знать заранее:**

- Выход за границу списка, деление на ноль или срез посреди символа UTF-8 **завершает весь процесс**, а не один обработчик. Запускайте бота под
  systemd, Docker или другим супервизором, который его перезапустит.
- Файлы для отправки целиком собираются в памяти.
- MongoDB работает только со входом SCRAM-SHA-256 и без адресов `mongodb+srv://`.
- Фильтру IP-адресов вебхука нужен заголовок `X-Forwarded-For` от обратного прокси.
- Для TLS берите `tls.awslc` (AWS-LC), как выше: собственная криптография Blood не проходила аудит.

## Документация

- [PARITY.md](PARITY.md): что чему соответствует и все известные отличия от Python.
- [DESIGN.md](DESIGN.md): как устроен порт и почему.
- `blood show --docs aiogram.Router` печатает документацию по имени.
- [Документация aiogram](https://docs.aiogram.dev) объясняет понятия: они те же.

## Разработка

| Путь | |
|---|---|
| `aiogram/` | библиотека |
| `examples/bots/` | примеры |
| `tools/`, `diff*/` | генераторы кода и сверка с Python |

```sh
blood check
blood test aiogram
```

Сверка порта с Python aiogram (нужен `redis-server`; `MONGOD` необязателен):

```sh
python -m venv venv && venv/bin/pip install "aiogram[redis,mongo,i18n,proxy]==3.34.0" pyyaml
git clone --depth 1 --branch v3.34.0 https://github.com/aiogram/aiogram ../aiogram-python
PYTHON=venv/bin/python EXAMPLES=../aiogram-python/examples MONGOD=/путь/к/mongod tools/verify.sh
```

Каждый `tools/diff_*.py` запускается и отдельно; в начале файла написано, что он сравнивает. С `BREAK=1` инструмент портит ответы порта и обязан
это заметить. `tools/fuzz.py` и `tools/fuzz_webhook.py` ищут данные, на которых порт падает.

## Участие

Issues и pull requests приветствуются, можно на русском. Как всё настроить, проверить и сравнить с Python, написано в
[CONTRIBUTING.md](CONTRIBUTING.md) (на английском).

## Безопасность

Об уязвимостях сообщайте закрыто, как описано в [SECURITY.md](SECURITY.md), а не в открытом issue.

## Лицензия

[MIT](LICENSE), как у aiogram. aiogram © Alex Root Junior и участники проекта.

Это неофициальный порт. Он не связан с проектом aiogram, Telegram и авторами Blood.
