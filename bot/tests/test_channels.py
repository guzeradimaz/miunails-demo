"""Оба адаптера через фейковые сессии (без сети и токенов):
Telegram - настоящий Dispatcher aiogram с подменённой BaseSession,
Viber - настоящий разбор вебхука (подпись, события) с подменённым POST в chatapi.viber.com."""
import asyncio
import hashlib
import hmac
import itertools
import json
from datetime import datetime

import pytest
from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, SendMessage, SendPhoto
from aiogram.types import (CallbackQuery, Chat, Contact, InlineKeyboardMarkup, Message, ReplyKeyboardMarkup,
                           ReplyKeyboardRemove, Update, User)
from aiohttp.test_utils import TestClient, TestServer

from app.channels.telegram import TelegramChannel, build_dispatcher
from app.channels.viber import ViberChannel, handle_webhook, verify_signature
from app.runtime import App
from tests.conftest import ADMIN_TG

_ids = itertools.count(1)


# ---------------- Telegram ----------------
class FakeTgSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls = []

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        if isinstance(method, (SendMessage, SendPhoto)):
            return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=int(method.chat_id), type="private"),
                           text=getattr(method, "text", None) or getattr(method, "caption", None))
        return True

    async def stream_content(self, *a, **kw):  # pragma: no cover
        yield b""

    async def close(self):
        pass


def tg_user(uid):
    return User(id=uid, is_bot=False, first_name="Анна")


def tg_msg(uid, text=None, **kw):
    return Message(message_id=next(_ids), date=datetime.now(), chat=Chat(id=uid, type="private"),
                   from_user=tg_user(uid), text=text, **kw)


@pytest.fixture
def tg(cfg, repo, svc):
    session = FakeTgSession()
    bot = Bot("42:TEST", session=session)
    app = App(cfg, repo, service=svc)
    app.channels["tg"] = TelegramChannel(cfg, bot)
    dp = build_dispatcher(app.on_incoming)

    def feed(ev):
        kind = "message" if isinstance(ev, Message) else "callback_query"
        asyncio.run(dp.feed_update(bot, Update(update_id=next(_ids), **{kind: ev})))

    return session, feed, app


def sent_to(session, chat_id):
    return [c for c in session.calls if isinstance(c, (SendMessage, SendPhoto)) and str(c.chat_id) == str(chat_id)]


def test_telegram_flow(tg, cfg, clock):
    session, feed, app = tg
    feed(tg_msg(555, "/start qr"))
    first = sent_to(session, 555)
    assert isinstance(first[0].reply_markup, ReplyKeyboardMarkup)
    assert first[0].reply_markup.keyboard[0][0].request_contact
    feed(tg_msg(555, contact=Contact(phone_number="375291112233", first_name="Анна", user_id=555)))
    calls = sent_to(session, 555)
    photos = [c for c in calls if isinstance(c, SendPhoto)]
    assert len(photos) == 3
    assert isinstance(calls[len(first)].reply_markup, ReplyKeyboardRemove)
    kb = photos[-1].reply_markup
    assert isinstance(kb, InlineKeyboardMarkup) and kb.inline_keyboard[0][0].url == cfg.studio["yandex_maps"]
    assert "0 из 6" in calls[-1].text
    assert any("подписалась" in c.text for c in sent_to(session, ADMIN_TG))
    # визит, +2 часа, оценка 5 через callback
    feed(tg_msg(555, "/demo_visit"))
    clock.add(hours=2, minutes=5)
    asyncio.run(app.tick())
    ask = sent_to(session, 555)[-1]
    data = ask.reply_markup.inline_keyboard[0][4].callback_data
    feed(CallbackQuery(id="1", from_user=tg_user(555), chat_instance="x", data=data, message=tg_msg(555, "x")))
    assert any(isinstance(c, AnswerCallbackQuery) for c in session.calls)
    last = sent_to(session, 555)[-2:]
    assert last[0].reply_markup.inline_keyboard[0][0].url == cfg.studio["yandex_review_url"]
    assert "1 из 6" in last[1].text


# ---------------- Viber ----------------
class FakeViber:
    def __init__(self):
        self.calls = []

    async def __call__(self, method, data):
        self.calls.append((method, data))
        return {"status": 0, "status_message": "ok"}

    def to(self, rid):
        return [d for m, d in self.calls if m == "send_message" and d.get("receiver") == rid]


def ev_msg(uid, text=None, **message):
    m = {"type": "text", "text": text} if text is not None else message
    return {"event": "message", "timestamp": 1, "sender": {"id": uid, "name": "Анна"}, "message": m}


@pytest.fixture
def vb(cfg, repo, svc):
    fake = FakeViber()
    app = App(cfg, repo, service=svc)
    app.channels["viber"] = ViberChannel(cfg, poster=fake)

    def post(ev):
        return asyncio.run(handle_webhook(cfg, json.dumps(ev).encode(), None, app.on_incoming))

    return fake, post, app


def test_viber_signature():
    body = b'{"event":"webhook"}'
    sig = hmac.new(b"tok", body, hashlib.sha256).hexdigest()
    assert verify_signature("tok", body, sig)
    assert not verify_signature("tok", body, "00")
    assert not verify_signature("tok", body, None)


def test_viber_flow(vb, cfg, clock):
    fake, post, app = vb
    # conversation_started: приветствие прямо в ответе вебхука, через API ничего не шлём
    code, welcome = post({"event": "conversation_started", "user": {"id": "U1", "name": "Анна"}, "context": "qr"})
    assert code == 200 and fake.to("U1") == []
    assert welcome["type"] == "text" and welcome["keyboard"]["Buttons"][0]["ActionType"] == "share-phone"
    assert welcome["min_api_version"] >= 3
    # «Поделиться номером» в Viber приходит как message type=contact
    post(ev_msg("U1", type="contact", contact={"name": "Анна", "phone_number": "375291112233"}))
    msgs = fake.to("U1")
    pics = [m for m in msgs if m["type"] == "picture"]
    assert [p["media"] for p in pics] == [cfg.media_base_url + f"route-{i}.jpg" for i in (1, 2, 3)]
    btns = pics[-1]["keyboard"]["Buttons"]
    assert btns[0]["ActionType"] == "open-url" and btns[0]["ActionBody"] == cfg.studio["yandex_maps"]
    assert "0 из 6" in msgs[-1]["text"]
    # reply-кнопка: ActionBody "act:card", скрытая (Silent)
    card_btn = [b for b in msgs[-1]["keyboard"]["Buttons"] if b["ActionType"] == "reply"][0]
    assert card_btn["ActionBody"].startswith("act:") and card_btn["Silent"] is True
    post(ev_msg("U1", "act:card"))
    assert "0 из 6" in fake.to("U1")[-1]["text"]
    # демо-путь: визит -> 2 часа -> оценка 5 -> ссылка на Яндекс -> карта 1 из 6
    post(ev_msg("U1", "/demo_visit"))
    post(ev_msg("U1", "/demo_2h"))
    ask = fake.to("U1")[-1]
    five = [b for b in ask["keyboard"]["Buttons"] if b["Text"].endswith(">5</font>")][0]
    post(ev_msg("U1", five["ActionBody"]))
    good, card = fake.to("U1")[-2:]
    assert good["keyboard"]["Buttons"][0]["ActionBody"] == cfg.studio["yandex_review_url"]
    assert "1 из 6" in card["text"]
    post(ev_msg("U1", "/demo_3w"))
    corr = fake.to("U1")[-1]
    assert cfg.studio["booking_url"] in [b["ActionBody"] for b in corr["keyboard"]["Buttons"]]


def test_viber_and_telegram_share_one_base(vb, tg, repo):
    """Клиентка из Viber и владелица в Telegram: одна база, одно ядро."""
    fake, post, vapp = vb
    session, feed, tapp = tg
    tapp.channels["viber"] = vapp.channels["viber"]
    vapp.channels["tg"] = tapp.channels["tg"]
    post(ev_msg("U2", "/start"))
    post(ev_msg("U2", "29 777-88-99"))
    assert repo.client_by_phone("375297778899").channel == "viber"
    assert any("Viber" in c.text for c in sent_to(session, ADMIN_TG))
    feed(tg_msg(int(ADMIN_TG), "/admin"))
    assert "Панель" in sent_to(session, ADMIN_TG)[-1].text


def test_http_api(cfg, repo, svc, monkeypatch):
    cfg.viber_token = "secret"
    app = App(cfg, repo, service=svc)

    async def go():
        async with TestClient(TestServer(app.web_app())) as cl:
            h = await (await cl.get("/health")).json()
            s = await (await cl.get("/api/stats")).json()
            bad = await cl.post("/viber/webhook", data=b'{"event":"webhook"}', headers={"X-Viber-Content-Signature": "x"})
            body = b'{"event":"webhook"}'
            sig = hmac.new(b"secret", body, hashlib.sha256).hexdigest()
            ok = await cl.post("/viber/webhook", data=body, headers={"X-Viber-Content-Signature": sig})
            return h, s, bad.status, ok.status

    h, s, bad, ok = asyncio.run(go())
    assert h["ok"] and "clients" in s and bad == 403 and ok == 200
