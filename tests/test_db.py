from datetime import date, datetime, timedelta

import pytest

from cms import db
from cms.auth import hash_code, hash_password

FIELDS = dict(name="Asha Rao", email="Asha@Example.com", phone="+91 9876543210", address="1 Main St",
              gender="Female", dob=date(1995, 5, 1), city="Pune", country="India")


def _customer(engine, username="asha", **overrides):
    return db.register_customer(engine, username, hash_password("Secret@123"), **{**FIELDS, **overrides})


def test_register_and_login(engine):
    cid = _customer(engine)
    user, msg = db.authenticate(engine, "asha", "Secret@123")
    assert user and user["customer_id"] == cid and user["role"] == "customer" and msg == ""
    assert db.get_customer(engine, cid)["email"] == "asha@example.com"  # stored lower-case
    assert db.email_taken(engine, "ASHA@example.com")
    assert db.username_taken(engine, "asha")


def test_sql_injection_is_just_text(engine):
    _customer(engine)
    user, _ = db.authenticate(engine, "asha' OR '1'='1", "x' OR '1'='1")
    assert user is None
    assert db.count_rows(engine)["users"] == 1


def test_unknown_user_and_wrong_password_look_the_same(engine):
    _customer(engine)
    assert db.authenticate(engine, "nobody", "x")[1] == db.authenticate(engine, "asha", "x")[1]


def test_lockout_after_repeated_failures(engine):
    _customer(engine)
    now = datetime(2026, 1, 1, 12)
    for _ in range(5):
        db.authenticate(engine, "asha", "wrong", now=now)
    user, msg = db.authenticate(engine, "asha", "Secret@123", now=now)
    assert user is None and "Too many" in msg
    user, _ = db.authenticate(engine, "asha", "Secret@123", now=now + timedelta(minutes=16))
    assert user is not None


def test_reset_code_single_use_and_expiry(engine):
    _customer(engine)
    uid = db.get_user(engine, "asha")["id"]
    now = datetime(2026, 1, 1, 12)
    db.create_reset_code(engine, uid, hash_code("123456"), now=now)
    assert not db.use_reset_code(engine, uid, "000000", now=now)
    assert db.use_reset_code(engine, uid, "123456", now=now)
    assert not db.use_reset_code(engine, uid, "123456", now=now)  # already used
    db.create_reset_code(engine, uid, hash_code("222222"), now=now)
    assert not db.use_reset_code(engine, uid, "222222", now=now + timedelta(minutes=16))  # expired


def test_reset_code_attempt_limit(engine):
    _customer(engine)
    uid = db.get_user(engine, "asha")["id"]
    now = datetime(2026, 1, 1, 12)
    db.create_reset_code(engine, uid, hash_code("123456"), now=now)
    for _ in range(5):
        db.use_reset_code(engine, uid, "999999", now=now)
    assert not db.use_reset_code(engine, uid, "123456", now=now)


def test_new_code_replaces_old(engine):
    _customer(engine)
    uid = db.get_user(engine, "asha")["id"]
    db.create_reset_code(engine, uid, hash_code("111111"))
    db.create_reset_code(engine, uid, hash_code("222222"))
    assert not db.use_reset_code(engine, uid, "111111")
    assert db.use_reset_code(engine, uid, "222222")


def test_membership_renewal_and_upgrade(engine):
    cid = _customer(engine)
    today = date(2026, 1, 1)
    first = db.buy_membership(engine, cid, "Basic", "1 Month", today)
    assert first["expires_on"] == date(2026, 1, 30)
    renewed = db.buy_membership(engine, cid, "Basic", "1 Month", date(2026, 1, 20))
    assert renewed["started_on"] == date(2026, 1, 31)  # extends, doesn't overlap
    upgrade = db.buy_membership(engine, cid, "Gold", "3 Months", date(2026, 1, 25))
    assert upgrade["started_on"] == date(2026, 1, 25)
    assert db.current_membership(engine, cid)["tier"] == "Gold"
    assert upgrade["tax"] == pytest.approx(230 * 0.15)


def test_unknown_plan_rejected(engine):
    cid = _customer(engine)
    with pytest.raises(ValueError):
        db.buy_membership(engine, cid, "Platinum", "1 Month")


def test_delete_customer_removes_everything(engine):
    cid = _customer(engine)
    other = _customer(engine, username="ben", email="ben@example.com", name="Ben")
    db.add_purchase(engine, cid, "Laptop", "Electronics", 900, 50)
    db.buy_membership(engine, cid, "Gold", "1 Year")
    db.create_reset_code(engine, db.get_user(engine, "asha")["id"], hash_code("123456"))
    db.delete_customer(engine, cid)
    counts = db.count_rows(engine)
    assert counts == {"customers": 1, "users": 1, "purchases": 0, "memberships": 0}
    assert db.get_customer(engine, other)


def test_negative_purchase_rejected(engine):
    cid = _customer(engine)
    with pytest.raises(ValueError):
        db.add_purchase(engine, cid, "Laptop", "Electronics", -5)


def test_update_customer_ignores_unknown_fields(engine):
    cid = _customer(engine)
    db.update_customer(engine, cid, city="Mumbai", id=999, password_hash="x")
    assert db.get_customer(engine, cid)["city"] == "Mumbai"
    assert db.get_customer(engine, cid)["id"] == cid
