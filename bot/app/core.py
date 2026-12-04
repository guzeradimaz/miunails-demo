"""Ядро бота: вся логика удержания в одном месте, без знания о Viber или Telegram.

handle(Incoming) -> [Delivery] - ответ на действие пользователя (и уведомления владелице).
tick(now) -> [Delivery] - то, что пора отправить по времени: оценка, коррекция, «мы скучаем».
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import texts
from .config import Config
from .db import Client, Repo, fmt_phone, norm_phone
from .messages import Button, Delivery, Incoming, Out

DAY = 86400


class Service:
    def __init__(self, cfg: Config, repo: Repo, now=None):
        self.cfg = cfg
        self.repo = repo
        self._now = now or cfg.now

    def now(self) -> datetime:
        return self._now()

    # ================= кнопки =================
    def _menu_kb(self) -> list[list[Button]]:
        return [
            [Button("📍 Как нас найти", "route"), Button("💳 Моя карта", "card")],
            [Button("📅 Записаться онлайн", url=self.cfg.studio["booking_url"])],
            [Button("📞 Связаться", "contacts")],
        ]

    def _admin_kb(self) -> list[list[Button]]:
        return [
            [Button("👥 Клиентки", "adm:clients"), Button("💤 Давно не были", "adm:away")],
            [Button("✅ Отметить визит", "adm:visit"), Button("➕ Новая клиентка", "adm:add")],
            [Button("📊 Статистика", "adm:stats")],
        ]

    def _back(self, admin: bool = False) -> list[Button]:
        return [Button("‹ В меню", "adm:menu" if admin else "menu")]

    # ================= вход =================
    def handle(self, inc: Incoming) -> list[Delivery]:
        repo = self.repo
        repo.ensure_chat(inc.channel, inc.chat_id, inc.name)
        outs: list[Out] = []
        extra: list[Delivery] = []
        admin = repo.is_admin(inc.channel, inc.chat_id)

        if inc.start is not None:
            outs, extra = self._start(inc)
        elif inc.phone:
            outs, extra = self._phone(inc, inc.phone)
        elif inc.text and inc.text.startswith("/"):
            outs, extra = self._command(inc, inc.text.split()[0].lower())
        elif inc.action:
            outs, extra = self._action(inc, inc.action, admin)
        elif inc.text:
            outs, extra = self._text(inc, inc.text.strip(), admin)
        return [Delivery(inc.channel, inc.chat_id, o) for o in outs] + extra

    def _to_admins(self, out: Out, skip: tuple[str, str] | None = None) -> list[Delivery]:
        return [Delivery(ch, cid, out) for ch, cid in self.repo.admin_chats() if (ch, cid) != skip]

    def _to_client(self, c: Client, outs: list[Out]) -> list[Delivery]:
        if not c.subscribed:
            return []
        return [Delivery(c.channel, c.chat_id, o) for o in outs]

    # ================= клиентка =================
    def _start(self, inc: Incoming):
        payload = (inc.start or "").strip()
        me = self.repo.client_by_chat(inc.channel, inc.chat_id)
        if payload.startswith("c") and payload[1:].isdigit():
            c = self.repo.get_client(int(payload[1:]))
            if c:
                c = self.repo.link_chat(c.id, inc.channel, inc.chat_id)
                return self._joined(c, inc)
        if me:
            return [Out(texts.menu(self.cfg), buttons=self._menu_kb())], []
        self.repo.set_state(inc.channel, inc.chat_id, "ask_phone", {"src": payload or inc.channel})
        return [Out(texts.welcome(self.cfg), buttons=[[Button("📱 Поделиться номером", share_phone=True)]]),
                Out(texts.ask_phone_hint())], []

    def _phone(self, inc: Incoming, raw: str):
        phone = norm_phone(raw)
        if not phone:
            return [Out(texts.bad_phone())], []
        _, data = self.repo.get_state(inc.channel, inc.chat_id)
        c = self.repo.client_by_phone(phone)
        if c:
            c = self.repo.link_chat(c.id, inc.channel, inc.chat_id)
        else:
            me = self.repo.client_by_chat(inc.channel, inc.chat_id)
            if me:  # уже в боте, просто обновила номер
                self.repo.update_client(me.id, phone=phone)
                c = self.repo.get_client(me.id)
            else:
                c = self.repo.add_client(inc.name or "Клиентка", phone, data.get("src", inc.channel), self.now(),
                                         inc.channel, inc.chat_id)
        self.repo.set_state(inc.channel, inc.chat_id, None)
        return self._joined(c, inc)

    def _joined(self, c: Client, inc: Incoming | None):
        """Клиентка в боте: маршрут до двери + карта. Владелице - короткое уведомление."""
        outs = [Out(texts.linked(self.cfg, c.name), remove_kb=True)] + self.route_outs() + [self.card_out(c)]
        ch = "Viber" if c.channel == "viber" else "Telegram"
        note = Out(f"🔔 {c.name} ({fmt_phone(c.phone)}) подписалась на бота в {ch}.")
        skip = (inc.channel, inc.chat_id) if inc else None
        return outs, self._to_admins(note, skip=skip)

    def route_outs(self) -> list[Out]:
        steps = self.cfg.route
        res = [Out(texts.route_intro(self.cfg))]
        for i, s in enumerate(steps):
            last = i == len(steps) - 1
            kb = [[Button("🗺 Открыть в Яндекс.Картах", url=self.cfg.studio["yandex_maps"])],
                  [Button("📞 Позвонить", "contacts"), Button("‹ В меню", "menu")]] if last else []
            res.append(Out(s["caption"], image=s["file"], buttons=kb))
        return res

    def progress(self, c: Client) -> tuple[int, int]:
        n = self.repo.visit_count(c.id)
        every = self.cfg.loyalty_every
        return (0 if n == 0 else (n - 1) % every + 1), n

    def card_out(self, c: Client) -> Out:
        p, n = self.progress(c)
        return Out(texts.card(self.cfg, p, n, c.bonus), buttons=[
            [Button("📅 Записаться онлайн", url=self.cfg.studio["booking_url"])], self._back()])

    def _action(self, inc: Incoming, a: str, admin: bool):
        me = self.repo.client_by_chat(inc.channel, inc.chat_id)
        if a.startswith("adm:"):
            if not admin:
                return [Out("Это раздел для владелицы.")], []
            return self._admin_action(inc, a[4:])
        if a == "menu":
            return [Out(texts.menu(self.cfg), buttons=self._menu_kb())], []
        if a == "route":
            return self.route_outs(), []
        if a == "card":
            if not me:
                return self._start(Incoming(inc.channel, inc.chat_id, inc.name, start=""))
            return [self.card_out(me)], []
        if a == "contacts":
            s = self.cfg.studio
            return [Out(texts.contacts(self.cfg), buttons=[
                [Button("💬 Viber", url=s["viber_chat"]), Button("📷 Instagram", url=s["instagram"])],
                self._back()])], []
        if a.startswith("rate:"):
            return self._rate(inc, me, a)
        return [Out(texts.menu(self.cfg), buttons=self._menu_kb())], []

    def _rate(self, inc: Incoming, me: Client | None, a: str):
        try:
            _, vid, n = a.split(":")
            vid, n = int(vid), int(n)
        except ValueError:
            return [], []
        v = self.repo.get_visit(vid)
        if not me or not v or v.client_id != me.id or not 1 <= n <= 5:
            return [Out("Эта оценка уже неактуальна.")], []
        if v.rating:
            return [Out(f"Вы уже поставили {v.rating}. Спасибо!")], []
        self.repo.update_visit(vid, rating=n)
        if n >= 4:
            outs = [Out(texts.rate_good(self.cfg), buttons=[
                [Button("⭐ Оставить отзыв на Яндекс.Картах", url=self.cfg.studio["yandex_review_url"])]]),
                self.card_out(me)]
            return outs, []
        self.repo.set_state(inc.channel, inc.chat_id, "feedback", {"visit": vid, "rating": n})
        note = Out(f"⚠️ {me.name} ({fmt_phone(me.phone)}) поставила {n} из 5. Ждём, что напишет.")
        return [Out(texts.rate_bad())], self._to_admins(note, skip=(inc.channel, inc.chat_id))

    def _text(self, inc: Incoming, text: str, admin: bool):
        state, data = self.repo.get_state(inc.channel, inc.chat_id)
        if state == "ask_phone":
            return self._phone(inc, text)
        if state == "feedback":
            me = self.repo.client_by_chat(inc.channel, inc.chat_id)
            self.repo.set_state(inc.channel, inc.chat_id, None)
            if me:
                self.repo.add_feedback(me.id, data.get("visit"), data.get("rating"), text, self.now())
                note = Out(f"🔒 Отзыв не для публики\n{me.name}, {fmt_phone(me.phone)}, оценка {data.get('rating')}:\n«{text}»")
                return [Out(texts.feedback_thanks(), buttons=[self._back()])], self._to_admins(note)
        if admin and state and state.startswith("adm_"):
            return self._admin_text(inc, state, data, text)
        if admin:
            return [Out(texts.admin_menu(self.cfg), buttons=self._admin_kb())], []
        if not self.repo.client_by_chat(inc.channel, inc.chat_id):
            return self._start(Incoming(inc.channel, inc.chat_id, inc.name, start=""))
        return [Out(texts.menu(self.cfg), buttons=self._menu_kb())], []

    # ================= команды =================
    def _command(self, inc: Incoming, cmd: str):
        if cmd in ("/menu", "/start"):
            return self._start(Incoming(inc.channel, inc.chat_id, inc.name, start=""))
        if cmd == "/card":
            return self._action(inc, "card", False)
        if cmd == "/route":
            return self.route_outs(), []
        if cmd == "/admin":
            if self.repo.is_admin(inc.channel, inc.chat_id):
                return [Out(texts.admin_menu(self.cfg), buttons=self._admin_kb())], []
            return [Out("Это раздел для владелицы.")], []
        if cmd.startswith("/demo"):
            return self._demo(inc, cmd)
        return [Out(texts.menu(self.cfg), buttons=self._menu_kb())], []

    # ================= владелица =================
    def _admin_action(self, inc: Incoming, a: str):
        ch, cid = inc.channel, inc.chat_id
        if a == "menu":
            self.repo.set_state(ch, cid, None)
            return [Out(texts.admin_menu(self.cfg), buttons=self._admin_kb())], []
        if a == "clients":
            return [self.clients_out()], []
        if a == "away":
            return [self.away_out()], []
        if a == "stats":
            return [self.stats_out()], []
        if a == "add":
            self.repo.set_state(ch, cid, "adm_add_name")
            return [Out("Имя клиентки?", buttons=[self._back(True)])], []
        if a == "visit":
            self.repo.set_state(ch, cid, "adm_visit")
            return [Out("Телефон клиентки или последние 4 цифры:", buttons=[self._back(True)])], []
        if a.startswith("client:"):
            c = self.repo.get_client(int(a.split(":")[1]))
            return ([self.client_card_out(c)] if c else [Out("Не найдена.")]), []
        if a.startswith("visit_ok:"):
            c = self.repo.get_client(int(a.split(":")[1]))
            if not c:
                return [Out("Не найдена.")], []
            return [self.record_visit(c)], []
        if a == "wb_new":
            ids = [c.id for c in self.away_clients() if c.subscribed]
            if not ids:
                return [Out("Некому отправлять: из давно не бывших никто не подписан на бота.", buttons=[self._back(True)])], []
            bid = self.repo.create_batch(ids, self.now())
            return [self.winback_proposal(bid, ids)], []
        if a.startswith("wb_send:"):
            return self.send_winback(int(a.split(":")[1]))
        if a.startswith("wb_skip:"):
            self.repo.close_batch(int(a.split(":")[1]), "skipped")
            return [Out("Хорошо, не отправляем.", buttons=[self._back(True)])], []
        return [Out(texts.admin_menu(self.cfg), buttons=self._admin_kb())], []

    def _admin_text(self, inc: Incoming, state: str, data: dict, text: str):
        ch, cid = inc.channel, inc.chat_id
        if state == "adm_add_name":
            self.repo.set_state(ch, cid, "adm_add_phone", {"name": text[:40]})
            return [Out(f"Телефон для «{text[:40]}»?", buttons=[self._back(True)])], []
        if state == "adm_add_phone":
            phone = norm_phone(text)
            if not phone:
                return [Out(texts.bad_phone())], []
            self.repo.set_state(ch, cid, None)
            c = self.repo.client_by_phone(phone)
            extra: list[Delivery] = []
            if c:
                head = f"Уже есть: {c.name}."
            else:
                c = self.repo.add_client(data.get("name", "Клиентка"), phone, "admin", self.now())
                head = f"Добавлена: {c.name}, {fmt_phone(phone)}."
            if c.subscribed:
                extra = self._to_client(c, [Out(f"{c.name}, вы записаны в {self.cfg.name}. Как нас найти:")] + self.route_outs())
                tail = "Она в боте - маршрут до двери отправлен."
            else:
                tail = "Отправьте ей ссылку - бот сразу пришлёт маршрут до двери:\n" + "\n".join(self.join_links(c.id))
            return [Out(f"{head}\n{tail}", buttons=[[Button("✅ Отметить визит", f"adm:visit_ok:{c.id}")], self._back(True)])], extra
        if state == "adm_visit":
            digits = "".join(x for x in text if x.isdigit())
            found = []
            if len(digits) == 4:
                found = [c for c in self.repo.clients() if c.phone and c.phone.endswith(digits)]
            else:
                c = self.repo.client_by_phone(norm_phone(text))
                found = [c] if c else []
            if not found:
                return [Out("Не нашла такую клиентку. Попробуйте ещё раз или ➕ Новая клиентка.",
                            buttons=[[Button("➕ Новая клиентка", "adm:add")], self._back(True)])], []
            self.repo.set_state(ch, cid, None)
            if len(found) == 1:
                return [self.record_visit(found[0])], []
            rows = [[Button(f"{c.name} {fmt_phone(c.phone)}", f"adm:visit_ok:{c.id}")] for c in found[:6]]
            return [Out("Несколько совпадений, выберите:", buttons=rows + [self._back(True)])], []
        self.repo.set_state(ch, cid, None)
        return [Out(texts.admin_menu(self.cfg), buttons=self._admin_kb())], []

    def join_links(self, cid: int) -> list[str]:
        links = []
        if self.cfg.tg_username:
            links.append(f"Telegram: https://t.me/{self.cfg.tg_username}?start=c{cid}")
        if self.cfg.viber_uri:
            links.append(f"Viber: viber://pa?chatURI={self.cfg.viber_uri}&context=c{cid}")
        return links or [f"(метка для ссылки: c{cid})"]

    def record_visit(self, c: Client, at: datetime | None = None) -> Out:
        """Визит = штамп на карте. Каждый N-й - со скидкой, бонус «мы скучаем» гасится."""
        n = self.repo.visit_count(c.id) + 1
        every = self.cfg.loyalty_every
        discount = self.cfg.discount_pct if n % every == 0 else 0
        self.repo.add_visit(c.id, at or self.now(), discount)
        p = (n - 1) % every + 1
        lines = [f"✅ Визит записан: {c.name}, карта {p} из {every}."]
        if discount:
            lines.append(f"💸 {every}-й визит: скидка {discount}% на этот визит.")
        if c.bonus:
            lines.append(f"🎁 У неё бонус: {c.bonus}. Учтите и считайте использованным.")
            self.repo.update_client(c.id, bonus=None)
        if c.subscribed:
            lines.append(f"Через {self.cfg.rate_after_hours} ч бот попросит оценку.")
        return Out("\n".join(lines), buttons=[self._back(True)])

    # ---- списки и статистика ----
    def _days_since(self, c: Client) -> int | None:
        lv = self.repo.last_visit(c.id)
        return None if not lv else (self.now() - lv.at).days

    def clients_out(self) -> Out:
        rows = []
        cl = self.repo.clients()
        cl.sort(key=lambda c: (self._days_since(c) is None, self._days_since(c) or 0))
        lines = [f"Клиентки: {len(cl)}"]
        for c in cl[:15]:
            p, n = self.progress(c)
            d = self._days_since(c)
            when = "ещё не была" if d is None else ("сегодня" if d == 0 else f"{d} дн. назад")
            bot = {"viber": "Viber", "tg": "TG"}.get(c.channel or "", "нет в боте")
            lines.append(f"• {c.name} - {p} из {self.cfg.loyalty_every}, {when}, {bot}")
        for c in cl[:6]:
            rows.append([Button(c.name, f"adm:client:{c.id}")])
        return Out("\n".join(lines), buttons=rows + [self._back(True)])

    def client_card_out(self, c: Client) -> Out:
        p, n = self.progress(c)
        d = self._days_since(c)
        rated = [v.rating for v in self.repo.visits(c.id) if v.rating]
        lines = [c.name, fmt_phone(c.phone),
                 f"Визитов: {n}, карта {p} из {self.cfg.loyalty_every}",
                 "Последний визит: " + ("нет" if d is None else f"{d} дн. назад"),
                 "Бот: " + {"viber": "Viber", "tg": "Telegram"}.get(c.channel or "", "не подписана")]
        if rated:
            lines.append("Оценки: " + ", ".join(map(str, rated)))
        if c.bonus:
            lines.append(f"Бонус: {c.bonus}")
        return Out("\n".join(lines), buttons=[[Button("✅ Визит сегодня", f"adm:visit_ok:{c.id}")], self._back(True)])

    def away_clients(self) -> list[Client]:
        limit = self.cfg.winback_after_days
        res = []
        for c in self.repo.clients():
            d = self._days_since(c)
            if d is not None and d >= limit:
                res.append(c)
        res.sort(key=lambda c: -(self._days_since(c) or 0))
        return res

    def away_out(self) -> Out:
        away = self.away_clients()
        limit = self.cfg.winback_after_days
        if not away:
            return Out(f"Все были за последние {limit} дней 👍", buttons=[self._back(True)])
        lines = [f"Не были {limit}+ дней: {len(away)}"]
        for c in away[:15]:
            mark = "" if c.subscribed else " (нет в боте)"
            sent = " · письмо отправлено" if c.winback_sent_at and c.winback_sent_at > self.repo.last_visit(c.id).at else ""
            lines.append(f"• {c.name} - {self._days_since(c)} дн.{mark}{sent}")
        subs = sum(1 for c in away if c.subscribed)
        rows = [[Button(f"💌 «Мы скучаем» ({subs})", "adm:wb_new")]] if subs else []
        return Out("\n".join(lines), buttons=rows + [self._back(True)])

    def stats(self) -> dict:
        now = self.now()
        cl = self.repo.clients()
        visits = self.repo.all_visits()
        per = {}
        for v in visits:
            per[v.client_id] = per.get(v.client_id, 0) + 1
        ratings = [v.rating for v in visits if v.rating]
        return {
            "clients": len(cl),
            "in_bot": sum(1 for c in cl if c.subscribed),
            "viber": sum(1 for c in cl if c.channel == "viber"),
            "telegram": sum(1 for c in cl if c.channel == "tg"),
            "visits_30d": sum(1 for v in visits if v.at >= now - timedelta(days=30)),
            "returning_pct": round(100 * sum(1 for x in per.values() if x >= 2) / len(per)) if per else 0,
            "ratings": len(ratings),
            "avg_rating": round(sum(ratings) / len(ratings), 1) if ratings else None,
            "to_yandex": sum(1 for r in ratings if r >= 4),
            "private_feedback": self.repo.feedback_count(),
            "away": len(self.away_clients()),
        }

    def stats_out(self) -> Out:
        s = self.stats()
        avg = s["avg_rating"] if s["avg_rating"] is not None else "-"
        text = (f"📊 {self.cfg.name}\n"
                f"Клиенток: {s['clients']}, в боте: {s['in_bot']} (Viber {s['viber']}, TG {s['telegram']})\n"
                f"Визитов за 30 дней: {s['visits_30d']}\n"
                f"Вернулись повторно: {s['returning_pct']}%\n"
                f"Оценок: {s['ratings']}, средняя {avg}\n"
                f"Позвали на Яндекс: {s['to_yandex']}, жалоб лично вам: {s['private_feedback']}\n"
                f"Не были {self.cfg.winback_after_days}+ дней: {s['away']}")
        return Out(text, buttons=[[Button("💤 Давно не были", "adm:away")], self._back(True)])

    # ---- «мы скучаем» ----
    def winback_proposal(self, bid: int, ids: list[int]) -> Out:
        names = []
        for i in ids[:8]:
            c = self.repo.get_client(i)
            if c:
                names.append(f"• {c.name} - {self._days_since(c)} дн.")
        more = f"\n…и ещё {len(ids) - 8}" if len(ids) > 8 else ""
        n = len(ids)
        text = (f"💤 {n} {texts.plural(n, 'клиентка не была', 'клиентки не были', 'клиенток не были')} "
                f"{self.cfg.winback_after_days}+ дней:\n" + "\n".join(names) + more +
                f"\nОтправить «Мы скучаем» с бонусом «{self.cfg.winback_bonus}»?")
        return Out(text, buttons=[[Button("✅ Отправить", f"adm:wb_send:{bid}"), Button("Не сейчас", f"adm:wb_skip:{bid}")]])

    def send_winback(self, bid: int):
        import json
        b = self.repo.get_batch(bid)
        if not b or b["status"] != "pending":
            return [Out("Эта рассылка уже обработана.")], []
        now = self.now()
        sent: list[Delivery] = []
        for i in json.loads(b["client_ids"]):
            c = self.repo.get_client(i)
            lv = self.repo.last_visit(i) if c else None
            if not c or not c.subscribed or not lv or (now - lv.at).days < self.cfg.winback_after_days:
                continue  # успела записаться или отписалась
            self.repo.update_client(i, winback_sent_at=now, bonus=self.cfg.winback_bonus)
            sent += self._to_client(c, [Out(texts.winback(self.cfg), buttons=[
                [Button("📅 Записаться онлайн", url=self.cfg.studio["booking_url"])],
                [Button("💳 Моя карта", "card")]])])
        self.repo.close_batch(bid, "sent")
        n = len(sent)
        return [Out(f"Отправлено: {n} {texts.plural(n, 'клиентке', 'клиенткам', 'клиенткам')}.", buttons=[self._back(True)])], sent

    # ================= по времени =================
    def tick(self, now: datetime | None = None, extra_admin: tuple[str, str] | None = None) -> list[Delivery]:
        now = now or self.now()
        cfg, repo = self.cfg, self.repo
        out: list[Delivery] = []
        # 1. оценка через N часов после визита (старые визиты не трогаем)
        for v in repo.all_visits():
            if v.rate_asked or v.at > now - timedelta(hours=cfg.rate_after_hours) or v.at < now - timedelta(days=2):
                continue
            repo.update_visit(v.id, rate_asked=1)
            c = repo.get_client(v.client_id)
            if c and c.subscribed and repo.last_visit(c.id).id == v.id:
                row = [Button(str(i), f"rate:{v.id}:{i}") for i in range(1, 6)]
                out += self._to_client(c, [Out(texts.rate_ask(cfg), buttons=[row])])
        # 2. коррекция через 21 день, если с тех пор не была; 3. «мы скучаем» после 45 дней - через владелицу
        wb: list[int] = []
        for c in repo.clients():
            lv = repo.last_visit(c.id)
            if not c.subscribed or not lv:
                continue
            days = (now - lv.at).days
            if not lv.correction_sent and cfg.correction_after_days <= days < cfg.winback_after_days:
                repo.update_visit(lv.id, correction_sent=1)
                out += self._to_client(c, [Out(texts.correction(cfg, days), buttons=[
                    [Button("📅 Записаться на коррекцию", url=cfg.studio["booking_url"])],
                    [Button("💳 Моя карта", "card")]])])
            if days >= cfg.winback_after_days:
                fresh_prop = c.winback_proposed_at and c.winback_proposed_at > lv.at
                fresh_sent = c.winback_sent_at and c.winback_sent_at > lv.at
                if not fresh_prop and not fresh_sent:
                    wb.append(c.id)
                    repo.update_client(c.id, winback_proposed_at=now)
        if wb:
            bid = repo.create_batch(wb, now)
            prop = self.winback_proposal(bid, wb)
            targets = set(repo.admin_chats())
            if extra_admin:
                targets.add(extra_admin)
            out += [Delivery(ch, cid, prop) for ch, cid in sorted(targets)]
        return out

    # ================= демо =================
    def _demo(self, inc: Incoming, cmd: str):
        if not self.cfg.demo_mode:
            return [Out("Демо-команды выключены (DEMO_MODE=0).")], []
        ch, cid = inc.channel, inc.chat_id
        if cmd == "/demo":
            return [Out(texts.DEMO_HELP)], []
        if cmd == "/demo_admin":
            on = not self.repo.get_chat(ch, cid)["demo_admin"]
            self.repo.set_demo_admin(ch, cid, on)
            if on:
                return [Out("🛠 Режим владелицы включён. Уведомления придут сюда же.", buttons=self._admin_kb())], []
            return [Out("Режим владелицы выключен.", buttons=self._menu_kb())], []
        if cmd == "/demo_reset":
            me = self.repo.client_by_chat(ch, cid)
            if me:
                self.repo.delete_client(me.id)
            self.repo.set_state(ch, cid, None)
            return [Out("Сброшено. Нажмите /start, чтобы пройти путь новой клиентки.")], []
        me = self.repo.client_by_chat(ch, cid)
        if not me:
            me = self.repo.add_client(inc.name or "Клиентка", None, "demo", self.now(), ch, cid)
        if cmd == "/demo_visit":
            return [self.record_visit(me)], []
        shifts = {"/demo_2h": 2 * 3600, "/demo_3w": 21 * DAY, "/demo_50d": 50 * DAY}
        if cmd in shifts:
            if not self.repo.last_visit(me.id):
                self.record_visit(me)
            self.repo.shift_client_back(me.id, shifts[cmd])
            lv = self.repo.last_visit(me.id)
            if cmd == "/demo_2h":
                self.repo.update_visit(lv.id, rate_asked=0)
            if cmd == "/demo_3w":
                self.repo.update_visit(lv.id, correction_sent=0, rate_asked=1)
            if cmd == "/demo_50d":
                self.repo.update_visit(lv.id, correction_sent=1, rate_asked=1)
                self.repo.update_client(me.id, winback_proposed_at=None, winback_sent_at=None)
            res = self.tick(extra_admin=(ch, cid) if cmd == "/demo_50d" else None)
            if not res:
                return [Out("Пока нечего отправлять.")], []
            mine = [d.out for d in res if (d.channel, d.chat_id) == (ch, cid)]
            return mine, [d for d in res if (d.channel, d.chat_id) != (ch, cid)]
        return [Out(texts.DEMO_HELP)], []
