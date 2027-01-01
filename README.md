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

Из другого репозитория пакет подключается через `Dep { name: "aiogram", source: .Git { url: .., rev: .., path: "aiogram" }, caps: [..] }`.
Права (`caps`) и `grants` возьмите из `examples/bots/package.blood` и `workspace.blood`.

## Проверка

```sh
blood check && blood test aiogram
python -m venv venv && venv/bin/pip install "aiogram[redis,mongo,i18n,proxy]==3.34.0" pyyaml
blood build diffhost.main -o target/diffhost --dev && venv/bin/python tools/diff_api.py 40 1
```

Каждый `tools/diff_*.py` прогоняет случайные данные через оригинал и через порт и сравнивает ответы; в начале файла написано, что ему нужно.

## Прежде чем ставить в прод

Blood — pre-alpha: авторы обещают ломать совместимость до 1.0 и называют свою криптографию неаудированной. Для TLS берите
`tls.awslc` (AWS-LC), как в примерах. Порт нигде не работал под настоящей нагрузкой.

Лицензия MIT, как у aiogram; © Alex Root Junior и участники aiogram.
