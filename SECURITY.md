# Security

## Reporting a vulnerability

Please don't describe it in a public issue. Report it privately: on GitHub open the **Security** tab of this repository and press
[**Report a vulnerability**](https://github.com/AI-Armless/aiogram-blood/security/advisories/new). Only you and the maintainer see the report.

If the button isn't there, open an issue that says only that you want to report a vulnerability, without any details, and wait for an answer.

Say what an attacker can do and how to repeat it. Never include a real bot token. If one has leaked, revoke it with
[@BotFather](https://t.me/BotFather) first.

This is an experimental personal project, so there is no promised response time.

## Supported versions

Fixes go to the `main` branch and into the next tag. Older tags don't get them.

## What counts

- Input from outside that ends the bot: an update, a webhook request, callback data, an answer of a server.
- A way around the secret token of a webhook, its IP filter, or the signature check of Web Apps and the Login Widget.
- A bot token or another secret in a log or an error text.

Problems in the original belong to [aiogram](https://github.com/aiogram/aiogram), those in the compiler, its HTTP or its TLS packages to
[Blood](https://github.com/anomalyco/blood). If you don't know which it is, report it here.

## Before you run a bot

- Blood is pre-alpha, and this port hasn't had a security audit.
- A trap, such as an index out of range in a handler, ends the whole process. Use a supervisor that restarts it.
- Use `tls.awslc` and `crypto.awslc` (AWS-LC). Blood's own cryptography isn't audited.
- Give a webhook a secret token. Its IP filter trusts `X-Forwarded-For`, so the reverse proxy must set that header itself.
