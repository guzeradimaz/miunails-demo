"""Точка входа.

python -m app.main              запуск: HTTP :8823 (вебхук Viber), Telegram long polling, планировщик
python -m app.main --check      сухая проверка без токенов и сети
python -m app.main --set-webhook  зарегистрировать VIBER_WEBHOOK_URL в Viber
"""
from __future__ import annotations

import asyncio
import logging
import sys
import tempfile

from aiohttp import web

from .config import load_config
from .db import Repo
from .messages import Incoming
from .runtime import App
from .seed import seed_if_empty

log = logging.getLogger("miu")


def check() -> int:
    """Конфиг, БД во временной папке, сид, сквозной прогон ядра, сборка обоих адаптеров и HTTP."""
    from aiogram import Bot

    from .channels.telegram import TelegramChannel, build_dispatcher
    from .channels.viber import ViberChannel, payload

    cfg = load_config()
    with tempfile.TemporaryDirectory() as tmp:
        repo = Repo(cfg, f"{tmp}/check.db")
        n = seed_if_empty(repo)
        app = App(cfg, repo)
        app.web_app()
        build_dispatcher(app.on_incoming)
        TelegramChannel(cfg, Bot("1:CHECK"))
        ViberChannel(cfg)
        res = app.service.handle(Incoming("viber", "check", "Check", start="qr"))
        payload(cfg, res[0].out, "check")
        s = app.service.stats()
        print(f"OK: seeded={n} clients={s['clients']} away={s['away']} loyalty={cfg.loyalty_every}/{cfg.discount_pct}% "
              f"port={cfg.api_port} demo_mode={cfg.demo_mode} tg={'set' if cfg.tg_token else 'missing'} "
              f"viber={'set' if cfg.viber_token else 'missing'}")
    return 0


async def set_webhook() -> int:
    from .channels.viber import ViberChannel

    cfg = load_config()
    if not cfg.viber_token or not cfg.viber_webhook_url:
        print("Нужны VIBER_TOKEN и VIBER_WEBHOOK_URL (https) в .env")
        return 1
    ch = ViberChannel(cfg)
    try:
        print(await ch.set_webhook(cfg.viber_webhook_url))
    finally:
        await ch.close()
    return 0


async def run() -> None:
    cfg = load_config()
    if not cfg.tg_token and not cfg.viber_token:
        sys.exit("Нет ни TG_TOKEN, ни VIBER_TOKEN. Скопируйте .env.example в .env и вставьте хотя бы один токен.")
    repo = Repo(cfg)
    if cfg.demo_mode and (n := seed_if_empty(repo)):
        log.info("demo seed: %s clients", n)
    app = App(cfg, repo)
    tasks, bot = [], None

    if cfg.viber_token:
        from .channels.viber import ViberChannel
        app.channels["viber"] = ViberChannel(cfg)
    if cfg.tg_token:
        from aiogram import Bot

        from .channels.telegram import TelegramChannel, build_dispatcher
        bot = Bot(cfg.tg_token)
        app.channels["tg"] = TelegramChannel(cfg, bot)
        dp = build_dispatcher(app.on_incoming)
        tasks.append(asyncio.create_task(dp.start_polling(bot, handle_signals=False)))

    runner = web.AppRunner(app.web_app())
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", cfg.api_port).start()
    log.info("http on :%s, channels: %s", cfg.api_port, ", ".join(app.channels))
    if "viber" in app.channels and cfg.viber_webhook_url:
        log.info("viber set_webhook: %s", await app.channels["viber"].set_webhook(cfg.viber_webhook_url))
    tasks.append(asyncio.create_task(app.scheduler()))
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            t.cancel()
        await runner.cleanup()
        if "viber" in app.channels:
            await app.channels["viber"].close()
        if bot:
            await bot.session.close()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if "--check" in sys.argv:
        sys.exit(check())
    if "--set-webhook" in sys.argv:
        sys.exit(asyncio.run(set_webhook()))
    asyncio.run(run())


if __name__ == "__main__":
    main()
