# aiogram-blood

Порт [aiogram](https://github.com/aiogram/aiogram) **3.34.0** (Bot API **10.5**) на язык [Blood](https://blood-lang.org) 0.0.30.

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
            "start" => { let _ = message.answer("Привет!").emit(ctx.bot)? },
            "echo" => { let _ = message.send_copy(.Id(message.chat.id))?.emit(ctx.bot)? },
            _ => fail aiogram.unknown(name),
        }
        .Done
    }
}
```

Целиком, с `main`, это `examples/bots/src/echo.blood`:

```sh
export PATH="$HOME/.blood/bin:$PATH"
BOT_TOKEN=... blood run bots.echo.main
```

## Что здесь есть

| Каталог | |
|---|---|
| `aiogram/` | библиотека |
| `examples/bots/` | примеры из репозитория aiogram |
| `tools/`, `diff*/` | генераторы кода и сверка с настоящим Python aiogram |
| `DESIGN.md` | как устроен порт и почему |
| `PARITY.md` | **все известные отличия от Python**, по модулям |

## Чем отличается от Python на вид

- Хендлер регистрируется по имени, а имя превращает в вызов слой `App`. Функцию, которая ходит в сеть, в Blood нельзя
  положить в переменную: нет динамической диспетчеризации и хранимых замыканий с эффектами.
- Необязательные объекты читаются через `aiogram.types.peek(message.from_user)`, а создаются через `aiogram.types.some(x)`.
- Сокращения берут те же аргументы, что в Python, и возвращают запрос; отправляет его `emit`:
  `message.answer("x", parse_mode: .Value("HTML"), reply_markup: aiogram.types.markup(keyboard)).emit(ctx.bot)?`.
- Сессия, хранилище, изоляция, журнал и часы — сервисы: в `main` подставляются настоящие, в тесте любые свои.

## Свой бот

Проще всего завести его в этом же рабочем пространстве: скопируйте `examples/bots` в соседнюю папку, оставьте в ней `common.blood` и нужный файл,
поменяйте `name` и `entry` в `package.blood` и пространство имён `bots` во всех оставшихся файлах: одно имя в двух пакетах не проходит проверку.
`common.blood` собирает всё, что нужно настоящему боту: TLS, DNS, HTTP и `aiogram.Live`
(сессия, хранилище в памяти, без изоляции событий). Вместо `aiogram.Live` можно назвать свои слои, например с Redis.

Отдельному проекту нужен такой `package.blood` (проверено: собирается и ведёт себя так же):

```blood
Package {
    name: "mybot"
    version: "0.1.0"
    src: "src"
    entry: "mybot.main"
    deps: [
        // url понимает и file:///путь/к/папке; rev — полный хеш коммита
        Dep { name: "aiogram", source: .Git { url: "..", rev: "..", path: "aiogram" }, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler, .Stdio] }
        Dep { name: "crypto", source: .Blood }
        Dep { name: "crypto.awslc", source: .Blood, caps: [.Random], allow_ffi: true }
        Dep { name: "http", source: .Blood, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Dep { name: "log", source: .Blood, caps: [.Clock, .Fs, .Stdio, .Tty, .Env] }
        Dep { name: "tls", source: .Blood, caps: [.Fs] }
        Dep { name: "tls.awslc", source: .Blood, caps: [.Fs, .Random], allow_ffi: true }
    ]
    grants: [
        Grant { via: ["aiogram", "pg"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["aiogram", "redis"], source: .Blood, caps: [.Clock, .Fs, .Net, .Random] }
        Grant { via: ["aiogram", "tls.io"], source: .Blood, caps: [.Fs, .Net] }
        Grant { via: ["http", "schedule"], source: .Blood, caps: [.Clock] }
    ]
}
```

Дальше `blood pkg lock && blood build mybot.main -o mybot`. Получается один исполняемый файл примерно на 8 МБ.

## Проверка

```sh
blood check && blood test aiogram
python -m venv venv && venv/bin/pip install "aiogram[redis,mongo,i18n,proxy]==3.34.0" pyyaml
git clone --depth 1 --branch v3.34.0 https://github.com/aiogram/aiogram ../aiogram-python
PYTHON=venv/bin/python EXAMPLES=../aiogram-python/examples MONGOD=/путь/к/mongod tools/verify.sh
```

`tools/verify.sh` собирает программы сверки, прогоняет одни и те же случайные данные через настоящий Python aiogram и через порт
и сравнивает ответы. Каждый `tools/diff_*.py` запускается и отдельно; в начале файла написано, что он сравнивает. С `BREAK=1`
инструмент портит ответ порта и обязан это заметить. `tools/fuzz.py` и `tools/fuzz_webhook.py` ищут данные, на которых порт падает.

## Скорость

Эхо-бот по long polling против локального сервера Bot API, два ядра (`tools/soak.py`):

| | обновлений в секунду | память |
|---|---|---|
| порт | около 4300, дальше не успевал сам тестовый сервер | 36 МБ после 2 млн обновлений |
| Python aiogram 3.34.0 | около 1450 | 173 МБ |

## Прежде чем ставить в прод

Ошибки вроде выхода за границу списка, деления на ноль или среза посреди буквы в Blood завершают **весь процесс**, а не один
обработчик, как в Python. Держите бота под systemd, Docker или другим супервизором, который его перезапустит.

Blood — pre-alpha: авторы обещают ломать совместимость до 1.0 и называют свою криптографию неаудированной. Для TLS берите
`tls.awslc` (AWS-LC), как в примерах. Порт нигде не работал под настоящей нагрузкой.

Лицензия MIT, как у aiogram; © Alex Root Junior и участники aiogram.
