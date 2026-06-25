"""Test fixture'ları — gerçek DB yerine in-memory SQLite kullan."""
import sqlite3

import pytest

from src.core import db


class FixedRng:
    """paper_broker testleri için deterministik 'rastgele' kaynak."""
    def __init__(self, value: float):
        self.value = value

    def random(self) -> float:
        return self.value


@pytest.fixture
def mem_db(monkeypatch):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    monkeypatch.setattr(db, "_conn", conn)
    db.init_db()
    yield conn
    conn.close()
    monkeypatch.setattr(db, "_conn", None)
