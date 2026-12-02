from cms import db, manage


def test_seed_refuses_non_empty_database(seeded):
    import pytest

    with pytest.raises(SystemExit):
        manage.seed_demo(n_customers=5, quiet=True)


def test_seed_is_reproducible(tmp_path, monkeypatch):
    from datetime import date

    counts = []
    for name in ("a.db", "b.db"):
        eng = db.make_engine(f"sqlite:///{(tmp_path / name).as_posix()}")
        monkeypatch.setattr(db, "get_engine", lambda eng=eng: eng)
        counts.append(manage.seed_demo(n_customers=30, months=6, seed=3, today=date(2026, 1, 1), quiet=True))
    assert counts[0] == counts[1]
