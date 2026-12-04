"""config.json (данные студии, правила) + переменные окружения (токены, админы)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Мини-загрузчик .env без зависимостей; уже заданные переменные не трогает."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _ids(name: str) -> set[str]:
    return {x.strip() for x in os.getenv(name, "").split(",") if x.strip()}


@dataclass
class Config:
    raw: dict
    studio: dict
    route: list[dict]
    media_base_url: str
    loyalty_every: int
    discount_pct: int
    rate_after_hours: int
    correction_after_days: int
    winback_after_days: int
    winback_bonus: str
    winback_text: str
    prices: list[dict]
    price_note: str
    tz: ZoneInfo
    api_port: int
    db_path: str
    demo_mode: bool
    tg_token: str
    tg_username: str
    viber_token: str
    viber_webhook_url: str
    viber_uri: str
    admins: dict[str, set[str]] = field(default_factory=dict)  # channel -> chat ids

    def now(self) -> datetime:
        """Текущее время по Минску, без tzinfo (так хранится в БД)."""
        return datetime.now(self.tz).replace(tzinfo=None, microsecond=0)

    @property
    def name(self) -> str:
        return self.studio["name"]


def load_config(path: Path | str | None = None, env_file: Path | str | None = None) -> Config:
    _load_dotenv(Path(env_file) if env_file else BASE_DIR / ".env")
    path = Path(path) if path else Path(os.getenv("CONFIG_PATH", BASE_DIR / "config.json"))
    raw = json.loads(path.read_text(encoding="utf-8"))
    iv, lo, wb = raw["intervals"], raw["loyalty"], raw["winback"]
    return Config(
        raw=raw,
        studio=raw["studio"],
        route=raw["route"]["steps"],
        media_base_url=os.getenv("MEDIA_BASE_URL", raw["route"]["media_base_url"]),
        loyalty_every=int(lo["every"]),
        discount_pct=int(lo["discount_pct"]),
        rate_after_hours=int(iv["rate_after_hours"]),
        correction_after_days=int(iv["correction_after_days"]),
        winback_after_days=int(iv["winback_after_days"]),
        winback_bonus=wb["bonus"],
        winback_text=wb["text"],
        prices=raw["prices"]["items"],
        price_note=raw["prices"]["note"],
        tz=ZoneInfo(raw.get("timezone", "Europe/Minsk")),
        api_port=int(os.getenv("API_PORT", raw.get("api_port", 8823))),
        db_path=os.getenv("DB_PATH", str(BASE_DIR / "data" / "miu.db")),
        demo_mode=os.getenv("DEMO_MODE", "1") == "1",
        tg_token=os.getenv("TG_TOKEN", ""),
        tg_username=os.getenv("TG_USERNAME", ""),
        viber_token=os.getenv("VIBER_TOKEN", ""),
        viber_webhook_url=os.getenv("VIBER_WEBHOOK_URL", ""),
        viber_uri=os.getenv("VIBER_URI", ""),
        admins={"tg": _ids("ADMIN_TG_IDS"), "viber": _ids("ADMIN_VIBER_IDS")},
    )
