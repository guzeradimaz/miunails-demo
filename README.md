# Miu Nails: proposal, demos and a working retention bot (Viber + Telegram)

A commercial proposal with live demos, made for the Miu Nails nail studio in Minsk (12V Makayonka St, basement floor). The demos are concepts made without the business's involvement. Prices, the loyalty rule, the "we miss you" bonus, all intervals and the route photos are placeholders marked as demo.

Live: https://guzerchuk.site/demo/miunails/

| Path | What it is |
| --- | --- |
| `public/index.html` | Commercial proposal (КП): pains, offer, embedded demos, price, timeline |
| `public/bot/` | Web emulator of the bot in the Viber look (no token needed): QR subscribe, 3-photo route to the door, loyalty card, rating after the visit, correction reminder, "we miss you" with owner confirmation, owner panel. Time controls «+2 часа», «+3 недели», «+50 дней» and an autoplay scenario (`bot/#play`) |
| `public/site/` | One-page site: price list, works placeholders, "how to find us" photo route + map, «Записаться» (the studio's dikidi) and «Viber» buttons, demo banner |
| `public/insta/` | Instagram Direct automation emulator (generic `index.html`, studio data in `brand.js`) |
| `public/tokens.css` | Shared design tokens (milk/sage, deep sage accent, Playfair Display + Golos Text) |
| `public/img/` | Stock photos from Wikimedia Commons and drawn route placeholders; see `img/CREDITS.txt` |
| `bot/` | The real bot: Python 3.11, one channel-agnostic core, two thin adapters (Viber REST API via aiohttp webhook, Telegram via aiogram 3), shared SQLite, pytest, Docker |
| `DEMO_SCRIPT.md` | 2-minute phone demo script and questions for the owner (Russian) |

## How the bot is built

```
bot/app/core.py            all logic: route, loyalty, rating, correction, win-back, owner panel, demo commands
bot/app/messages.py        Out / Button / Incoming / Delivery - the only types the core knows
bot/app/channels/viber.py  webhook parsing + signature check, Out -> send_message (keyboard, picture)
bot/app/channels/telegram.py  aiogram router -> Incoming, Out -> sendMessage / sendPhoto
bot/app/runtime.py         glue: deliveries to channels, scheduler (every 60 s), HTTP app
bot/app/db.py              SQLite: chats, clients, visits, feedback, win-back batches
bot/config.json            the only file with studio data, prices, loyalty rule, bonus, intervals (all "демо")
```

The studio keeps booking in dikidi. The bot never books: correction reminders and "we miss you" link to `studio.booking_url`.

What it does:

- **Join**: the owner adds a client (name + phone) and sends her a personal link, or the client scans a QR at the reception (`viber://pa?chatURI=<uri>&context=qr`, `t.me/<bot>?start=qr`) and shares her phone. Either way she immediately gets "how to find us": 3 photos (entrance from the end of the building, stairs down, the door) and an «Открыть в Яндекс.Картах» button.
- **Loyalty card**: each visit the owner marks is a stamp; every `loyalty.every`-th visit gets `loyalty.discount_pct`. The client sees "4 из 6".
- **Rating**: `rate_after_hours` after a visit: "Понравилось? Оцените 1-5". 4-5 → link to the Yandex Maps review page; 1-3 → "write what went wrong", the text goes privately to the owner.
- **Correction**: `correction_after_days` after the last visit, if she has not been back: reminder with a button to dikidi.
- **We miss you**: clients absent `winback_after_days`+ are collected into a batch, the owner gets the list and confirms the broadcast; the bonus is stored on the client and shown to the owner at the next visit.
- **Owner panel** (`/admin`): clients, who has been away long, visit stats, mark a visit, add a client.
- **Demo mode** (`DEMO_MODE=1`): seeded demo clients; `/demo`, `/demo_admin` (owner mode for yourself), `/demo_visit`, `/demo_2h`, `/demo_3w`, `/demo_50d`, `/demo_reset`. Works the same in Viber (type the command) and Telegram.
- **HTTP** on `:8823`: `POST /viber/webhook`, `GET /health`, `GET /api/stats`.

## Run

```bash
cd bot
cp .env.example .env               # tokens and admin ids; at least one channel
python3.11 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m app.main --check         # dry start, no tokens or network needed
pytest -q                          # core scenario + both channels through fake sessions
python -m app.main                 # HTTP :8823 (Viber webhook) + Telegram long polling + scheduler
```

Web pages are static: `cd public && python3 -m http.server 8080`.

## Docker

```bash
cd bot
cp .env.example .env
docker compose up -d --build
docker compose logs -f
```

SQLite lives in the `bot-data` volume (`/data/miu.db`); `config.json` and `media/` are mounted read-only, so edit them on the server and `docker compose restart`. The port is bound to `127.0.0.1:8823`; put nginx with HTTPS in front, Viber only calls HTTPS webhooks:

```nginx
location /viber/webhook { proxy_pass http://127.0.0.1:8823; }
```

## Deploy the pages

```bash
cd .. && ./deploy.sh miunails
```

## Get a Viber bot token

1. Go to https://partners.viber.com, sign in with the Viber account of the studio's phone.
2. Create a Bot Account: name, URI (e.g. `miunails`), avatar, category. Check the current terms first: since 2024 Viber creates new bots for businesses under a commercial agreement, which may include a monthly fee.
3. Copy the token from the bot's Info page into `VIBER_TOKEN`, the URI into `VIBER_URI`.
4. Set `VIBER_WEBHOOK_URL=https://<your-domain>/viber/webhook` (valid HTTPS certificate required). The bot registers it on start, or run `python -m app.main --set-webhook`. Viber sends a test callback at once, so the server must already be running.
5. Owner id: write anything to the bot, the sender id is in the logs (`docker compose logs`); put it into `ADMIN_VIBER_IDS`. Until then `/demo_admin` works in demo mode.
6. Route photos in Viber are sent by URL: put the real photos at `route.media_base_url` (public HTTPS) with the file names from `config.json`; Telegram sends the same files from `bot/media/`.

## Get a Telegram token

1. [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token into `TG_TOKEN`, the username into `TG_USERNAME`.
2. Your Telegram id from [@userinfobot](https://t.me/userinfobot) → `ADMIN_TG_IDS`.

The owner can sit in either messenger: both channels share one database, so a client from Viber shows up in the owner's Telegram panel and vice versa.

## Change prices, rules and texts

Everything studio-specific is in `bot/config.json`: `studio` (address, phone, `booking_url`, `yandex_maps`, `yandex_review_url`), `route.steps`, `loyalty`, `intervals`, `winback` (text + bonus), `prices`. Short message texts are in `bot/app/texts.py`. The site's price list is the `SERVICES` array in `public/site/index.html`; the emulator's data is `CFG` at the top of the script in `public/bot/index.html`.

Author: Dmitry Guzerchuk, [guzerchuk.site](https://guzerchuk.site), [@guzerchuk](https://t.me/guzerchuk)
