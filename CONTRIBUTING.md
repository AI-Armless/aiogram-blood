# Contributing

Issues and pull requests are welcome, in English or Russian.

## The rule behind everything

The port behaves as **aiogram 3.34.0**, its quirks included. When you aren't sure what is right, run Python and do the same. If Blood makes
that impossible, the difference goes into [PARITY.md](PARITY.md), in the section of its module.

Changes made in aiogram after the tag `v3.34.0` aren't here yet.

## Reporting a bug

Open an issue with:

- the smallest code that shows the problem, in Blood and, if you can, in Python;
- what each of them does;
- the output of `blood --version` and your platform.

Never paste a real bot token. If you did, revoke it with [@BotFather](https://t.me/BotFather).

Security problems go [another way](SECURITY.md).

## Setting up

You need Blood 0.0.30, see [Requirements](README.md#requirements). Then:

```sh
blood pkg fetch
blood check
blood test aiogram
```

A whole test run needs a few gigabytes of memory. While you work, name the namespace: `blood test aiogram.filters`.

To compare with Python, install the original next to the port:

```sh
python -m venv venv && venv/bin/pip install "aiogram[redis,mongo,i18n,proxy]==3.34.0" pyyaml
git clone --depth 1 --branch v3.34.0 https://github.com/aiogram/aiogram ../aiogram-python
```

## Making a change

1. **Write a test.** Tests live beside the code, in files that end with `_tests.blood`.
2. **Don't edit generated files.** They start with `// Code generated` and name their generator in `tools/`. Change that and run it again.
3. **Run the comparison** of the module you touched. Each tool says at its top what it needs and which program to build:

   | You changed | Run |
   |---|---|
   | types, methods, the client | `diff_api.py`, `diff_invalid.py`, `diff_shortcuts.py`, `diff_wire.py` |
   | filters, magic filters | `diff_filters.py` |
   | routers, middlewares, polling, webhooks | `diff_dispatch.py`, `check_live.py` |
   | states, scenes, storages | `diff_fsm.py`, `diff_scene.py`, `diff_mongo.py` |
   | utilities | `diff_text.py` |
   | the testing toolkit | `diff_world.py`, `diff_modeling.py`, `diff_actors.py` |
   | examples | `e2e_bots.py` |

   `tools/verify.sh` runs all of them.
4. **Think about input from outside.** A trap, such as an index out of range, ends the whole bot, not one handler. `tools/fuzz.py` and
   `tools/fuzz_webhook.py` look for such input.
5. Keep a pull request to one subject, and say in it how you compared the result with Python.

Every pull request is checked on Linux x86-64: `blood check`, `blood test aiogram` and a release build. The comparison with Python doesn't run
there, so please run it yourself.

## Generated code

The Bot API layer comes from the models of the installed Python package. This reproduces it:

```sh
venv/bin/python tools/ir.py tools/api.json
venv/bin/python tools/shortcuts.py ../aiogram-python tools/shortcuts.json
for name in gen gen_validate gen_magic gen_testing gen_diffhost; do venv/bin/python "tools/$name.py"; done
git diff --stat
```

With aiogram 3.34.0 on Python 3.13 the last command prints nothing. To move to a newer aiogram, install it in the same way, run these commands,
and then port by hand what changed outside of the types and methods.

[DESIGN.md](DESIGN.md) explains how the port is built.

## License

What you contribute is published under the [MIT license](LICENSE) of the project.
