"""Database schema and queries (SQLAlchemy Core).

Works with SQLite (default, zero setup) and MySQL. Every query is
parameterised by SQLAlchemy, so user input never becomes part of the SQL.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas as pd
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    event,
    func,
    insert,
    select,
    update,
)
from sqlalchemy.engine import Engine

from . import settings
from .auth import check_password, code_matches

metadata = MetaData()

customers = Table(
    "customers",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("name", String(80), nullable=False),
    Column("email", String(120), nullable=False, unique=True),
    Column("phone", String(20), nullable=False),
    Column("address", String(200)),
    Column("gender", String(10)),
    Column("dob", Date),
    Column("city", String(60)),
    Column("country", String(60)),
    Column("created_at", DateTime, nullable=False, default=datetime.now),
)

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", String(40), nullable=False, unique=True),
    Column("password_hash", String(100), nullable=False),
    Column("role", String(10), nullable=False),  # "admin" or "customer"
    Column("customer_id", Integer, ForeignKey("customers.id", ondelete="CASCADE")),
    Column("failed_logins", Integer, nullable=False, default=0),
    Column("locked_until", DateTime),
    Column("last_login", DateTime),
    Column("created_at", DateTime, nullable=False, default=datetime.now),
)

purchases = Table(
    "purchases",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("customer_id", Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("item", String(80), nullable=False),
    Column("category", String(40), nullable=False),
    Column("amount", Float, nullable=False),  # what the customer paid
    Column("discount", Float, nullable=False, default=0.0),  # what they saved
    Column("purchased_at", DateTime, nullable=False, index=True),
)

memberships = Table(
    "memberships",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("customer_id", Integer, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True),
    Column("tier", String(10), nullable=False),
    Column("duration", String(20), nullable=False),
    Column("started_on", Date, nullable=False),
    Column("expires_on", Date, nullable=False),
    Column("price", Float, nullable=False),
    Column("tax", Float, nullable=False),
    Column("created_at", DateTime, nullable=False, default=datetime.now),
)

password_resets = Table(
    "password_resets",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    Column("code_hash", String(64), nullable=False),
    Column("expires_at", DateTime, nullable=False),
    Column("attempts", Integer, nullable=False, default=0),
    Column("used", Boolean, nullable=False, default=False),
)

CUSTOMER_FIELDS = ("name", "email", "phone", "address", "gender", "dob", "city", "country")


def make_engine(url: str | None = None) -> Engine:
    url = url or settings.database_url()
    engine = create_engine(url, pool_pre_ping=True, future=True)
    if engine.dialect.name == "sqlite":

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record):  # pragma: no cover - driver hook
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    metadata.create_all(engine)
    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """The app-wide engine (tables are created on first use)."""
    return make_engine()


# --------------------------------------------------------------------------- users


def username_taken(engine: Engine, username: str) -> bool:
    with engine.connect() as conn:
        return conn.execute(select(users.c.id).where(users.c.username == username.strip())).first() is not None


def email_taken(engine: Engine, email: str, exclude_customer_id: int | None = None) -> bool:
    query = select(customers.c.id).where(func.lower(customers.c.email) == email.strip().lower())
    if exclude_customer_id is not None:
        query = query.where(customers.c.id != exclude_customer_id)
    with engine.connect() as conn:
        return conn.execute(query).first() is not None


def create_admin(engine: Engine, username: str, password_hash: str) -> int:
    with engine.begin() as conn:
        result = conn.execute(
            insert(users).values(username=username.strip(), password_hash=password_hash, role="admin")
        )
        return int(result.inserted_primary_key[0])


def register_customer(engine: Engine, username: str, password_hash: str, created_at: datetime | None = None, **fields) -> int:
    """Create a customer and their login in one transaction. Returns the customer id."""
    values = {k: fields.get(k) for k in CUSTOMER_FIELDS}
    values["email"] = values["email"].strip().lower()
    values["created_at"] = created_at or datetime.now()
    with engine.begin() as conn:
        customer_id = int(conn.execute(insert(customers).values(**values)).inserted_primary_key[0])
        conn.execute(
            insert(users).values(
                username=username.strip(),
                password_hash=password_hash,
                role="customer",
                customer_id=customer_id,
                created_at=values["created_at"],
            )
        )
    return customer_id


def get_user(engine: Engine, username: str) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(select(users).where(users.c.username == username.strip())).mappings().first()
    return dict(row) if row else None


def get_user_by_id(engine: Engine, user_id: int) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(select(users).where(users.c.id == user_id)).mappings().first()
    return dict(row) if row else None


def user_for_customer(engine: Engine, customer_id: int) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(select(users).where(users.c.customer_id == customer_id)).mappings().first()
    return dict(row) if row else None


def find_user_by_email(engine: Engine, email: str) -> dict | None:
    """The login (and customer email) for a registered email address."""
    query = (
        select(users, customers.c.email, customers.c.name)
        .join(customers, users.c.customer_id == customers.c.id)
        .where(func.lower(customers.c.email) == email.strip().lower())
    )
    with engine.connect() as conn:
        row = conn.execute(query).mappings().first()
    return dict(row) if row else None


def authenticate(engine: Engine, username: str, password: str, now: datetime | None = None) -> tuple[dict | None, str]:
    """Check a login. Returns ``(user, "")`` on success or ``(None, reason)``.

    Accounts lock for a few minutes after repeated failures. Unknown users and
    wrong passwords give the same message so usernames can't be guessed.
    """
    now = now or datetime.now()
    user = get_user(engine, username)
    if user and user["locked_until"] and user["locked_until"] > now:
        minutes = max(1, int((user["locked_until"] - now).total_seconds() // 60) + 1)
        return None, f"Too many failed attempts. Try again in {minutes} minute(s)."
    if not check_password(password, user["password_hash"] if user else None):
        if user:
            failures = (user["failed_logins"] or 0) + 1
            values = {"failed_logins": failures}
            if failures >= settings.MAX_FAILED_LOGINS:
                values = {"failed_logins": 0, "locked_until": now + timedelta(minutes=settings.LOCKOUT_MINUTES)}
            with engine.begin() as conn:
                conn.execute(update(users).where(users.c.id == user["id"]).values(**values))
        return None, "Incorrect username or password."
    with engine.begin() as conn:
        conn.execute(
            update(users).where(users.c.id == user["id"]).values(failed_logins=0, locked_until=None, last_login=now)
        )
    return user, ""


def set_password(engine: Engine, user_id: int, password_hash: str) -> None:
    with engine.begin() as conn:
        conn.execute(
            update(users)
            .where(users.c.id == user_id)
            .values(password_hash=password_hash, failed_logins=0, locked_until=None)
        )


def set_password_by_username(engine: Engine, username: str, password_hash: str) -> bool:
    user = get_user(engine, username)
    if not user:
        return False
    set_password(engine, user["id"], password_hash)
    return True


# --------------------------------------------------------------------------- reset codes


def create_reset_code(engine: Engine, user_id: int, code_hash: str, now: datetime | None = None) -> None:
    """Store a hashed one-time code. Older unused codes for the user stop working."""
    now = now or datetime.now()
    with engine.begin() as conn:
        conn.execute(update(password_resets).where(password_resets.c.user_id == user_id).values(used=True))
        conn.execute(
            insert(password_resets).values(
                user_id=user_id,
                code_hash=code_hash,
                expires_at=now + timedelta(minutes=settings.RESET_CODE_MINUTES),
            )
        )


def use_reset_code(engine: Engine, user_id: int, code: str, now: datetime | None = None) -> bool:
    """Check a reset code. A correct code is consumed; wrong guesses are limited."""
    now = now or datetime.now()
    with engine.begin() as conn:
        row = (
            conn.execute(
                select(password_resets)
                .where(password_resets.c.user_id == user_id, password_resets.c.used.is_(False))
                .order_by(password_resets.c.id.desc())
            )
            .mappings()
            .first()
        )
        if not row or row["expires_at"] < now or row["attempts"] >= settings.RESET_CODE_ATTEMPTS:
            return False
        if code_matches(code, row["code_hash"]):
            conn.execute(update(password_resets).where(password_resets.c.id == row["id"]).values(used=True))
            return True
        conn.execute(
            update(password_resets).where(password_resets.c.id == row["id"]).values(attempts=row["attempts"] + 1)
        )
        return False


# --------------------------------------------------------------------------- customers


def get_customer(engine: Engine, customer_id: int) -> dict | None:
    with engine.connect() as conn:
        row = conn.execute(select(customers).where(customers.c.id == customer_id)).mappings().first()
    return dict(row) if row else None


def update_customer(engine: Engine, customer_id: int, **fields) -> None:
    values = {k: v for k, v in fields.items() if k in CUSTOMER_FIELDS}
    if "email" in values:
        values["email"] = values["email"].strip().lower()
    if not values:
        return
    with engine.begin() as conn:
        conn.execute(update(customers).where(customers.c.id == customer_id).values(**values))


def delete_customer(engine: Engine, customer_id: int) -> None:
    """Delete a customer with their login, purchases and memberships."""
    with engine.begin() as conn:
        user_ids = [r[0] for r in conn.execute(select(users.c.id).where(users.c.customer_id == customer_id))]
        if user_ids:
            conn.execute(delete(password_resets).where(password_resets.c.user_id.in_(user_ids)))
        conn.execute(delete(users).where(users.c.customer_id == customer_id))
        conn.execute(delete(purchases).where(purchases.c.customer_id == customer_id))
        conn.execute(delete(memberships).where(memberships.c.customer_id == customer_id))
        conn.execute(delete(customers).where(customers.c.id == customer_id))


# --------------------------------------------------------------------------- purchases


def add_purchase(
    engine: Engine,
    customer_id: int,
    item: str,
    category: str,
    amount: float,
    discount: float = 0.0,
    purchased_at: datetime | None = None,
) -> int:
    if amount < 0 or discount < 0:
        raise ValueError("Amounts can't be negative.")
    with engine.begin() as conn:
        result = conn.execute(
            insert(purchases).values(
                customer_id=customer_id,
                item=item.strip(),
                category=category,
                amount=round(float(amount), 2),
                discount=round(float(discount), 2),
                purchased_at=purchased_at or datetime.now(),
            )
        )
        return int(result.inserted_primary_key[0])


def add_purchases_bulk(engine: Engine, rows: list[dict]) -> None:
    if rows:
        with engine.begin() as conn:
            conn.execute(insert(purchases), rows)


def customer_purchases(engine: Engine, customer_id: int) -> pd.DataFrame:
    query = (
        select(purchases.c.id, purchases.c.purchased_at, purchases.c.item, purchases.c.category, purchases.c.amount, purchases.c.discount)
        .where(purchases.c.customer_id == customer_id)
        .order_by(purchases.c.purchased_at.desc())
    )
    with engine.connect() as conn:
        return pd.read_sql(query, conn, parse_dates=["purchased_at"])


# --------------------------------------------------------------------------- memberships


def current_membership(engine: Engine, customer_id: int) -> dict | None:
    """The membership with the latest expiry date (it may already have expired)."""
    query = (
        select(memberships)
        .where(memberships.c.customer_id == customer_id)
        .order_by(memberships.c.expires_on.desc(), memberships.c.id.desc())
    )
    with engine.connect() as conn:
        row = conn.execute(query).mappings().first()
    return dict(row) if row else None


def membership_history(engine: Engine, customer_id: int) -> pd.DataFrame:
    query = (
        select(memberships.c.tier, memberships.c.duration, memberships.c.started_on, memberships.c.expires_on, memberships.c.price, memberships.c.tax)
        .where(memberships.c.customer_id == customer_id)
        .order_by(memberships.c.started_on.desc())
    )
    with engine.connect() as conn:
        return pd.read_sql(query, conn)


def plan_quote(tier: str, duration: str) -> tuple[float, float]:
    """Price and tax for a plan."""
    price = float(settings.PLAN_PRICES[tier][duration])
    return price, round(price * settings.TAX_RATE, 2)


def buy_membership(engine: Engine, customer_id: int, tier: str, duration: str, today: date | None = None) -> dict:
    """Buy or renew a plan.

    Renewing the same tier while it is still active extends it from the
    current expiry date. A different tier starts today and ends the old plan.
    """
    if tier not in settings.PLAN_PRICES or duration not in settings.DURATIONS:
        raise ValueError("Unknown plan.")
    today = today or date.today()
    current = current_membership(engine, customer_id)
    start = today
    with engine.begin() as conn:
        if current and current["expires_on"] >= today:
            if current["tier"] == tier:
                start = current["expires_on"] + timedelta(days=1)
            else:
                conn.execute(
                    update(memberships)
                    .where(memberships.c.id == current["id"])
                    .values(expires_on=today - timedelta(days=1) if current["started_on"] < today else current["started_on"])
                )
        price, tax = plan_quote(tier, duration)
        values = dict(
            customer_id=customer_id,
            tier=tier,
            duration=duration,
            started_on=start,
            expires_on=start + timedelta(days=settings.DURATIONS[duration] - 1),
            price=price,
            tax=tax,
            created_at=datetime.combine(today, datetime.now().time()),
        )
        values["id"] = int(conn.execute(insert(memberships).values(**values)).inserted_primary_key[0])
    return values


def admin_set_membership(engine: Engine, membership_id: int, tier: str, expires_on: date) -> None:
    if tier not in settings.PLAN_PRICES:
        raise ValueError("Unknown tier.")
    with engine.begin() as conn:
        conn.execute(update(memberships).where(memberships.c.id == membership_id).values(tier=tier, expires_on=expires_on))


def add_memberships_bulk(engine: Engine, rows: list[dict]) -> None:
    if rows:
        with engine.begin() as conn:
            conn.execute(insert(memberships), rows)


# --------------------------------------------------------------------------- analytics data


def load_frames(engine: Engine) -> dict[str, pd.DataFrame]:
    """All customer, purchase and membership rows as DataFrames for analysis."""
    with engine.connect() as conn:
        return {
            "customers": pd.read_sql(select(customers), conn, parse_dates=["created_at", "dob"]),
            "purchases": pd.read_sql(select(purchases), conn, parse_dates=["purchased_at"]),
            "memberships": pd.read_sql(select(memberships), conn, parse_dates=["started_on", "expires_on", "created_at"]),
        }


def count_rows(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {
            t.name: int(conn.execute(select(func.count()).select_from(t)).scalar_one())
            for t in (customers, users, purchases, memberships)
        }
