"""Сборка: ядро + два адаптера + HTTP (вебхук Viber, /health, /api/stats) + планировщик."""
from __future__ import annotations

import asyncio
import logging

from aiohttp import web

from .channels.viber import handle_webhook
from .config import Config
from .core import Service
from .db import Repo
from .messages import Delivery, Incoming, Out

log = logging.getLogger("miu")


class App:
    def __init__(self, cfg: Config, repo: Repo, channels: dict | None = None, service: Service | None = None):
        self.cfg = cfg
        self.repo = repo
        self.service = service or Service(cfg, repo)
        self.channels = channels or {}  # "tg" -> TelegramChannel, "viber" -> ViberChannel

    async def deliver(self, deliveries: list[Delivery]) -> None:
        for d in deliveries:
            ch = self.channels.get(d.channel)
            if not ch:
                log.info("no channel %s for %s", d.channel, d.chat_id)
                continue
            try:
                await ch.send(d.chat_id, d.out)
            except Exception as e:  # клиентка заблокировала бота и т.п. - не роняем остальных
                log.warning("send %s:%s failed: %s", d.channel, d.chat_id, e)

    async def on_incoming(self, inc: Incoming, inline: bool = False) -> list[Out]:
        log.info("in %s:%s (%s)", inc.channel, inc.chat_id, inc.name)  # отсюда id владелицы для ADMIN_*_IDS
        res = self.service.handle(inc)
        if not inline:
            await self.deliver(res)
            return []
        own = [d.out for d in res if (d.channel, d.chat_id) == (inc.channel, inc.chat_id)]
        await self.deliver([d for d in res if (d.channel, d.chat_id) != (inc.channel, inc.chat_id)])
        return own

    async def tick(self) -> None:
        await self.deliver(self.service.tick())

    async def scheduler(self, every: int = 60) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("tick failed")
            await asyncio.sleep(every)

    # ---------- HTTP ----------
    def web_app(self) -> web.Application:
        app = web.Application()

        async def health(_):
            return web.json_response({"ok": True, "channels": sorted(self.channels)})

        async def stats(_):
            return web.json_response(self.service.stats())

        async def viber(request: web.Request):
            body = await request.read()
            code, data = await handle_webhook(self.cfg, body, request.headers.get("X-Viber-Content-Signature"),
                                              self.on_incoming)
            return web.json_response(data, status=code)

        app.router.add_get("/health", health)
        app.router.add_get("/api/stats", stats)
        app.router.add_post("/viber/webhook", viber)
        return app
