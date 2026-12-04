"""Канало-независимые сообщения. Ядро (core.py) думает только этими типами,
адаптеры Telegram и Viber переводят их в свои API."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Button:
    text: str
    action: str | None = None  # внутреннее действие, например "card" или "rate:12:5"
    url: str | None = None  # внешняя ссылка (dikidi, Яндекс.Карты)
    share_phone: bool = False  # «Поделиться номером»


@dataclass
class Out:
    text: str
    image: str | None = None  # имя файла из config.route (media/ локально, media_base_url для Viber)
    buttons: list[list[Button]] = field(default_factory=list)  # ряды кнопок
    remove_kb: bool = False  # Telegram: убрать клавиатуру «Поделиться номером»


@dataclass
class Incoming:
    channel: str  # "tg" | "viber"
    chat_id: str
    name: str | None = None
    text: str | None = None
    action: str | None = None
    phone: str | None = None
    start: str | None = None  # None - не старт; "" - старт без метки; "qr", "c12" - метка


@dataclass
class Delivery:
    channel: str
    chat_id: str
    out: Out
