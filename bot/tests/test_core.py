"""Ядро без каналов: весь сценарий удержания на Incoming/Delivery."""
from app.db import norm_phone
from app.messages import Incoming
from tests.conftest import ADMIN_TG

V = ("viber", "v-anna")


def say(svc, **kw):
    return svc.handle(Incoming(*V, name="Анна", **kw))


def mine(deliveries, who=V):
    return [d.out for d in deliveries if (d.channel, d.chat_id) == who]


def to_admin(deliveries):
    return [d.out for d in deliveries if (d.channel, d.chat_id) == ("tg", ADMIN_TG)]


def urls(out):
    return [b.url for row in out.buttons for b in row if b.url]


def actions(out):
    return [b.action for row in out.buttons for b in row if b.action]


def subscribe(svc):
    say(svc, start="qr")
    return say(svc, phone="+375 29 111-22-33")


def test_norm_phone():
    assert norm_phone("+375 (29) 210-39-49") == "375292103949"
    assert norm_phone("80292103949") == "375292103949"
    assert norm_phone("29 210 39 49") == "375292103949"
    assert norm_phone("привет") is None


def test_new_client_gets_route_and_card(svc, cfg):
    first = say(svc, start="qr")
    assert any(b.share_phone for row in first[0].out.buttons for b in row)
    res = subscribe(svc)
    outs = mine(res)
    imgs = [o.image for o in outs if o.image]
    assert imgs == ["route-1.jpg", "route-2.jpg", "route-3.jpg"]
    assert cfg.studio["yandex_maps"] in urls(outs[4])
    assert "0 из 6" in outs[-1].text
    assert "подписалась" in to_admin(res)[0].text


def test_full_retention_flow(svc, repo, clock, cfg):
    subscribe(svc)
    c = repo.client_by_chat(*V)
    # владелица отмечает визит по последним 4 цифрам
    admin = ("tg", ADMIN_TG)
    svc.handle(Incoming(*admin, action="adm:visit"))
    r = svc.handle(Incoming(*admin, text="2233"))
    assert "1 из 6" in r[0].out.text
    # через 2 часа - оценка
    assert svc.tick() == []
    clock.add(hours=2, minutes=1)
    ask = mine(svc.tick())
    assert len(ask) == 1 and len(ask[0].buttons[0]) == 5
    rate5 = [a for a in actions(ask[0]) if a.endswith(":5")][0]
    good = mine(say(svc, action=rate5))
    assert cfg.studio["yandex_review_url"] in urls(good[0])
    assert "1 из 6" in good[1].text
    assert svc.tick() == []  # повторно не спрашивает
    # через 3 недели - коррекция со ссылкой на dikidi
    clock.add(days=21)
    corr = mine(svc.tick())
    assert "коррекц" in corr[0].text and cfg.studio["booking_url"] in urls(corr[0])
    assert svc.tick() == []
    # 45+ дней - предложение владелице, не клиентке
    clock.add(days=25)
    t = svc.tick()
    assert mine(t) == []
    prop = to_admin(t)[0]
    assert "Анна" in prop.text
    send = [a for a in actions(prop) if a.startswith("adm:wb_send")][0]
    assert svc.tick() == []  # не предлагает дважды
    res = svc.handle(Incoming(*admin, action=send))
    assert "Отправлено: 1" in res[0].out.text
    wb = mine(res)
    assert "скучаем" in wb[0].text and cfg.winback_bonus in wb[0].text
    assert repo.get_client(c.id).bonus == cfg.winback_bonus
    # повторное нажатие ничего не шлёт
    assert mine(svc.handle(Incoming(*admin, action=send))) == []
    # пришла снова - бонус гасится, карта 2 из 6
    r = svc.handle(Incoming(*admin, action=f"adm:visit_ok:{c.id}"))
    assert "2 из 6" in r[0].out.text and "бонус" in r[0].out.text
    assert repo.get_client(c.id).bonus is None


def test_sixth_visit_discount(svc, repo):
    subscribe(svc)
    c = repo.client_by_chat(*V)
    for _ in range(5):
        out = svc.record_visit(c)
    assert "5 из 6" in out.text and "скидка" not in out.text
    assert "Следующий визит - со скидкой" in svc.card_out(c).text
    out = svc.record_visit(c)
    assert "6 из 6" in out.text and "скидка 15%" in out.text
    assert repo.last_visit(c.id).discount == 15
    assert "1 из 6" in svc.record_visit(c).text


def test_low_rating_goes_private(svc, repo, clock):
    subscribe(svc)
    c = repo.client_by_chat(*V)
    v = repo.add_visit(c.id, clock())
    clock.add(hours=3)
    svc.tick()
    r = say(svc, action=f"rate:{v.id}:2")
    assert "только владелица" in mine(r)[0].text
    assert not any(u and "yandex" in u for o in mine(r) for u in urls(o))
    assert "2 из 5" in to_admin(r)[0].text
    r = say(svc, text="Долго ждала, покрытие скололось")
    assert "передали" in mine(r)[0].text
    assert "скололось" in to_admin(r)[0].text
    assert svc.stats()["private_feedback"] == 1


def test_admin_adds_client_then_she_joins_by_link(svc, repo, monkeypatch, cfg):
    cfg.tg_username = "miu_bot"
    admin = ("tg", ADMIN_TG)
    svc.handle(Incoming(*admin, action="adm:add"))
    svc.handle(Incoming(*admin, text="Ольга"))
    r = svc.handle(Incoming(*admin, text="+375 33 444-55-66"))
    assert "t.me/miu_bot?start=c" in r[0].out.text
    cid = repo.client_by_phone("375334445566").id
    res = svc.handle(Incoming("tg", "555", "Оля", start=f"c{cid}"))
    outs = mine(res, ("tg", "555"))
    assert "Ольга" in outs[0].text and len([o for o in outs if o.image]) == 3


def test_admin_screens_and_guard(svc, repo):
    from app.seed import seed_if_empty
    seed_if_empty(repo)
    admin = ("tg", ADMIN_TG)
    assert "Клиентки: 12" in svc.handle(Incoming(*admin, action="adm:clients"))[0].out.text
    away = svc.handle(Incoming(*admin, action="adm:away"))[0].out.text
    assert "нет в боте" in away
    st = svc.handle(Incoming(*admin, action="adm:stats"))[0].out.text
    assert "Вернулись повторно" in st
    assert "владелицы" in say(svc, action="adm:stats")[0].out.text  # клиентке нельзя


def test_demo_commands(svc, repo):
    say(svc, start="qr")
    say(svc, phone="291112233")
    assert "1 из 6" in say(svc, text="/demo_visit")[0].out.text
    r = say(svc, text="/demo_2h")
    assert "Оцените" in mine(r)[0].text
    r = say(svc, text="/demo_3w")
    assert "коррекц" in mine(r)[0].text
    r = say(svc, text="/demo_50d")
    prop = mine(r)[0]  # в демо предложение приходит и самой клиентке-владелице
    send = [a for a in actions(prop) if a.startswith("adm:wb_send")][0]
    assert "владелицы" in say(svc, action=send)[0].out.text  # без /demo_admin кнопка закрыта
    say(svc, text="/demo_admin")
    assert "скучаем" in mine(say(svc, action=send))[1].text
    say(svc, text="/demo_reset")
    assert repo.client_by_chat(*V) is None
