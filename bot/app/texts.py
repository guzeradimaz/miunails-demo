"""Тексты бота. Короткие: 1-3 строки. Данные студии и правила - из config.json."""
from __future__ import annotations

from .config import Config


def plural(n: int, one: str, few: str, many: str) -> str:
    n10, n100 = n % 10, n % 100
    if n10 == 1 and n100 != 11:
        return one
    if 2 <= n10 <= 4 and not 12 <= n100 <= 14:
        return few
    return many


def welcome(cfg: Config) -> str:
    return (f"Здравствуйте! Это бот {cfg.name}.\n"
            "Подскажем дорогу до двери, будем копить визиты на карте и напомним о коррекции.\n"
            "Поделитесь номером, чтобы найти вашу запись.")


def ask_phone_hint() -> str:
    return "Или просто напишите номер, например 29 123-45-67."


def bad_phone() -> str:
    return "Не похоже на номер. Напишите, например: 29 123-45-67."


def linked(cfg: Config, name: str) -> str:
    return f"Готово, {name}! Вы в клубе {cfg.name}.\nСначала - как нас найти, вход не с улицы:"


def route_intro(cfg: Config) -> str:
    return f"{cfg.studio['address']}.\nТри фото от торца дома до двери:"


def route_done() -> str:
    return "Если не нашли - позвоните, встретим."


def menu(cfg: Config) -> str:
    return f"{cfg.name} · {cfg.studio['address'].replace('Минск, ', '')}\nЧем помочь?"


def stamps(progress: int, every: int) -> str:
    return "●" * progress + "○" * (every - progress)


def card(cfg: Config, progress: int, total: int, bonus: str | None) -> str:
    every = cfg.loyalty_every
    lines = [f"Карта {cfg.name}: {progress} из {every}", stamps(progress, every)]
    left = every - progress
    if progress == every:
        lines.append(f"{every}-й визит - со скидкой {cfg.discount_pct}%. Новая карта со следующего.")
    elif left == 1:
        lines.append(f"Следующий визит - со скидкой {cfg.discount_pct}%!")
    else:
        lines.append(f"Ещё {left} {plural(left, 'визит', 'визита', 'визитов')} до скидки {cfg.discount_pct}%.")
    if bonus:
        lines.append(f"Ваш бонус: {bonus}.")
    return "\n".join(lines)


def contacts(cfg: Config) -> str:
    s = cfg.studio
    return f"{s['address']}\nТелефон, Viber, Telegram: {s['phone']}\nInstagram: @{s['instagram'].rstrip('/').split('/')[-1]}"


def rate_ask(cfg: Config) -> str:
    return f"Спасибо, что были у нас! Понравилось?\nОцените визит от 1 до 5."


def rate_good(cfg: Config) -> str:
    return ("Спасибо! Нам очень приятно.\n"
            "Если не сложно - оставьте пару слов на Яндекс.Картах, это помогает новым клиенткам найти нас.")


def rate_bad() -> str:
    return ("Жаль, что не всё понравилось.\n"
            "Напишите, что пошло не так. Это прочитает только владелица, публично ничего не появится.")


def feedback_thanks() -> str:
    return "Спасибо, передали владелице. Она свяжется с вами."


def correction(cfg: Config, days: int) -> str:
    return (f"Прошло {days} {plural(days, 'день', 'дня', 'дней')} после маникюра - пора на коррекцию.\n"
            "Выберите удобное время онлайн:")


def winback(cfg: Config) -> str:
    return cfg.winback_text.format(bonus=cfg.winback_bonus)


def admin_menu(cfg: Config) -> str:
    return f"Панель {cfg.name}"


DEMO_HELP = (
    "Демо-команды:\n"
    "/demo_admin - режим владелицы вкл/выкл\n"
    "/demo_visit - отметить себе визит сейчас\n"
    "/demo_2h - прошло 2 часа: просьба оценить\n"
    "/demo_3w - прошло 3 недели: коррекция\n"
    "/demo_50d - прошло 50 дней: «мы скучаем»\n"
    "/demo_reset - начать заново"
)
