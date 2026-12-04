"""Тонкий адаптер Viber (REST Bot API, вебхук на aiohttp): события -> Incoming, Out -> send_message.

Документация: https://developers.viber.com/docs/api/rest-bot-api/
Кнопки «reply» шлют боту текст ActionBody; мы кладём туда "act:<действие>" и прячем его (Silent).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Awaitable, Callable

import aiohttp

from ..config import Config
from ..messages import Incoming, Out

log = logging.getLogger("miu.viber")
API = "https://chatapi.viber.com/pa"
ACT = "act:"
PURPLE = "#7360F2"


def verify_signature(token: str, body: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    expected = hmac.new(token.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def keyboard(out: Out) -> dict | None:
    if not out.buttons:
        return None
    buttons = []
    for row in out.buttons:
        cols = max(1, 6 // len(row))
        for b in row:
            btn = {"Columns": cols, "Rows": 1, "Text": f"<font color='#FFFFFF'>{b.text}</font>", "BgColor": PURPLE,
                   "TextSize": "regular", "TextHAlign": "center", "TextVAlign": "middle"}
            if b.share_phone:
                btn.update(ActionType="share-phone", ActionBody="phone")
            elif b.url:
                btn.update(ActionType="open-url", ActionBody=b.url, OpenURLType="external")
            else:
                btn.update(ActionType="reply", ActionBody=ACT + (b.action or "menu"), Silent=True)
            buttons.append(btn)
    return {"Type": "keyboard", "DefaultHeight": False, "InputFieldState": "regular", "Buttons": buttons}


def payload(cfg: Config, out: Out, receiver: str | None = None) -> dict:
    p: dict = {"sender": {"name": cfg.name[:28]}, "min_api_version": 7}
    if receiver:
        p["receiver"] = receiver
    if out.image:
        p.update(type="picture", text=out.text[:768], media=cfg.media_base_url + out.image)
    else:
        p.update(type="text", text=out.text)
    kb = keyboard(out)
    if kb:
        p["keyboard"] = kb
    return p


Poster = Callable[[str, dict], Awaitable[dict]]


class ViberChannel:
    name = "viber"

    def __init__(self, cfg: Config, poster: Poster | None = None):
        self.cfg = cfg
        self._poster = poster
        self._session: aiohttp.ClientSession | None = None

    async def post(self, method: str, data: dict) -> dict:
        if self._poster:  # тесты: фейковая сессия
            return await self._poster(method, data)
        if not self._session:
            self._session = aiohttp.ClientSession(headers={"X-Viber-Auth-Token": self.cfg.viber_token})
        async with self._session.post(f"{API}/{method}", json=data) as r:
            res = await r.json(content_type=None)
        if res.get("status") != 0:
            log.warning("viber %s -> %s", method, res)
        return res

    async def send(self, chat_id: str, out: Out) -> None:
        await self.post("send_message", payload(self.cfg, out, chat_id))

    async def set_webhook(self, url: str) -> dict:
        return await self.post("set_webhook", {
            "url": url, "send_name": True, "send_photo": False,
            "event_types": ["delivered", "seen", "failed", "subscribed", "unsubscribed", "conversation_started"]})

    async def close(self) -> None:
        if self._session:
            await self._session.close()

    # ---------- вход ----------
    @staticmethod
    def to_incoming(ev: dict) -> Incoming | None:
        """Событие вебхука -> Incoming. None - событие не требует ответа."""
        kind = ev.get("event")
        if kind == "conversation_started":
            u = ev.get("user", {})
            return Incoming("viber", u.get("id", ""), u.get("name"), start=ev.get("context") or "")
        if kind != "message":
            return None
        s, m = ev.get("sender", {}), ev.get("message", {})
        base = dict(channel="viber", chat_id=s.get("id", ""), name=s.get("name"))
        if m.get("type") == "contact":
            return Incoming(**base, phone=(m.get("contact") or {}).get("phone_number"))
        text = (m.get("text") or "").strip()
        if text.startswith(ACT):
            return Incoming(**base, action=text[len(ACT):])
        if text.split(" ")[0].lower() == "/start":
            parts = text.split(maxsplit=1)
            return Incoming(**base, start=parts[1] if len(parts) > 1 else "")
        if m.get("type") == "text" and text:
            return Incoming(**base, text=text)
        return None


async def handle_webhook(cfg: Config, body: bytes, signature: str | None,
                         on_incoming: Callable[[Incoming, bool], Awaitable[list[Out]]]) -> tuple[int, dict]:
    """Разбор POST от Viber. on_incoming(inc, inline): при inline=True ответы этому чату не отправляются,
    а возвращаются - для conversation_started Viber разрешает только одно приветствие прямо в теле ответа."""
    if cfg.viber_token and not verify_signature(cfg.viber_token, body, signature):
        return 403, {"error": "bad signature"}
    try:
        ev = json.loads(body)
    except ValueError:
        return 400, {"error": "bad json"}
    inc = ViberChannel.to_incoming(ev)
    if not inc:
        return 200, {}
    inline = ev.get("event") == "conversation_started"
    outs = await on_incoming(inc, inline)
    if inline and outs:
        return 200, payload(cfg, outs[0])
    return 200, {}
