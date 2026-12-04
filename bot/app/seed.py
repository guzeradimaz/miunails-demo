"""Демо-база: условные клиентки без чатов (никому ничего не уходит), чтобы списки и статистика были живыми."""
from __future__ import annotations

from datetime import timedelta

from .db import Repo

# (дней назад для каждого визита, оценки последнего визита)
PATTERN = [
    ([3, 24, 47, 70, 95], 5), ([1, 30], 5), ([12, 35, 60], 4), ([52, 75, 100], None), ([64], None),
    ([6, 28, 50, 73, 96, 120, 140], 5), ([18], 5), ([80, 110], None), ([9, 33], 2), ([47, 70, 93, 115], 5),
    ([25, 49], 4), ([2], None),
]


def seed_if_empty(repo: Repo) -> int:
    if repo.clients():
        return 0
    now = repo.cfg.now()
    for i, (days, rating) in enumerate(PATTERN, 1):
        c = repo.add_client(f"Клиентка {i:02d} (демо)", f"37529000{i:04d}", "demo", now - timedelta(days=max(days) + 1))
        for d in sorted(days, reverse=True):
            v = repo.add_visit(c.id, now - timedelta(days=d, hours=3))
            repo.update_visit(v.id, rate_asked=1, correction_sent=1)
        if rating:
            repo.update_visit(repo.last_visit(c.id).id, rating=rating)
    return len(PATTERN)
