"""Тонкий адаптер Telegram (aiogram 3): апдейты -> Incoming, Out -> sendMessage/sendPhoto."""
from __future__ import annotations

import logging
from pathlib import Path

from aiogram import Bot, Dispatcher, F, Router
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
                           Message, ReplyKeyboardMarkup, ReplyKeyboardRemove)

from ..config import BASE_DIR, Config
from ..messages import Incoming, Out

log = logging.getLogger("miu.tg")
MEDIA = BASE_DIR / "media"


def markup(out: Out):
    if any(b.share_phone for row in out.buttons for b in row):
        return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=b.text, request_contact=True)
                                              for b in row if b.share_phone] for row in out.buttons],
                                   resize_keyboard=True, one_time_keyboard=True)
    if out.buttons:
        return InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=b.text, url=b.url) if b.url else InlineKeyboardButton(text=b.text, callback_data=b.action)
             for b in row] for row in out.buttons])
    if out.remove_kb:
        return ReplyKeyboardRemove()
    return None


class TelegramChannel:
    name = "tg"

    def __init__(self, cfg: Config, bot: Bot):
        self.cfg = cfg
        self.bot = bot

    async def send(self, chat_id: str, out: Out) -> None:
        kb = markup(out)
        if out.image:
            path = MEDIA / out.image
            photo = FSInputFile(path) if path.exists() else self.cfg.media_base_url + out.image
            await self.bot.send_photo(int(chat_id), photo, caption=out.text, reply_markup=kb)
        else:
            await self.bot.send_message(int(chat_id), out.text, reply_markup=kb)


def build_dispatcher(handle) -> Dispatcher:
    """handle: async (Incoming) -> None. Вся логика - в ядре, тут только перевод апдейтов."""
    router = Router(name="miu")

    def base(m_user, chat_id) -> dict:
        return {"channel": "tg", "chat_id": str(chat_id), "name": m_user.first_name if m_user else None}

    @router.message(F.contact)
    async def on_contact(m: Message):
        await handle(Incoming(**base(m.from_user, m.chat.id), phone=m.contact.phone_number))

    @router.message(F.text)
    async def on_text(m: Message):
        t = m.text.strip()
        if t.split()[0] == "/start":
            parts = t.split(maxsplit=1)
            await handle(Incoming(**base(m.from_user, m.chat.id), start=parts[1] if len(parts) > 1 else ""))
        else:
            await handle(Incoming(**base(m.from_user, m.chat.id), text=t))

    @router.callback_query(F.data)
    async def on_cb(q: CallbackQuery):
        await q.answer()
        await handle(Incoming(**base(q.from_user, q.message.chat.id if q.message else q.from_user.id), action=q.data))

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    return dp
