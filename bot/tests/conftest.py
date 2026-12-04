import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import load_config  # noqa: E402
from app.core import Service  # noqa: E402
from app.db import Repo  # noqa: E402

ADMIN_TG = "900"


class Clock:
    """Управляемое «сейчас»: понедельник 7 декабря 2026, 12:00 по Минску."""

    def __init__(self):
        self.t = datetime(2026, 12, 7, 12, 0)

    def __call__(self):
        return self.t

    def add(self, **kw):
        self.t += timedelta(**kw)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def cfg(monkeypatch, tmp_path, clock):
    for k in ("TG_TOKEN", "VIBER_TOKEN", "ADMIN_VIBER_IDS", "VIBER_URI", "TG_USERNAME"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ADMIN_TG_IDS", ADMIN_TG)
    monkeypatch.setenv("DEMO_MODE", "1")
    c = load_config(env_file=tmp_path / "none.env")
    monkeypatch.setattr(type(c), "now", lambda self: clock())
    return c


@pytest.fixture
def repo(cfg, tmp_path):
    return Repo(cfg, str(tmp_path / "t.db"))


@pytest.fixture
def svc(cfg, repo, clock):
    return Service(cfg, repo, now=clock)
