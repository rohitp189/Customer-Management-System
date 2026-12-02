import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cms import db  # noqa: E402


@pytest.fixture
def engine(tmp_path):
    return db.make_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    """A small seeded demo database."""
    from datetime import date

    from cms import manage

    eng = db.make_engine(f"sqlite:///{(tmp_path / 'seed.db').as_posix()}")
    monkeypatch.setattr(db, "get_engine", lambda: eng)
    manage.seed_demo(n_customers=60, months=12, seed=1, today=date(2026, 6, 15), quiet=True)
    return eng
