"""Setup and admin commands.

python -m cms.manage init-db                  # create the tables
python -m cms.manage create-admin             # prompts for username and password
python -m cms.manage seed-demo                # demo admin, customers, purchases, memberships
python -m cms.manage reset-password USERNAME  # set a new password for any user
"""

from __future__ import annotations

import argparse
import getpass
import sys
from datetime import date, datetime, timedelta

import numpy as np

from . import db, settings
from .auth import hash_password, password_problems

DEMO_ADMIN = ("admin", "Admin@123")
DEMO_PASSWORD = "Customer@123"

# (country, city, weight, first names, last names, phone prefix)
REGIONS = [
    ("India", ["Mumbai", "Delhi", "Bengaluru", "Pune", "Hyderabad", "Chennai"], 0.42,
     ["Aarav", "Vivaan", "Aditya", "Rohan", "Arjun", "Kabir", "Ishaan", "Priya", "Ananya", "Diya", "Saanvi", "Meera",
      "Kavya", "Neha", "Riya", "Sana"],
     ["Sharma", "Patel", "Iyer", "Reddy", "Khan", "Mehta", "Gupta", "Nair", "Singh", "Kulkarni", "Das", "Joshi"], "+91"),
    ("United States", ["New York", "Chicago", "Austin", "Seattle"], 0.2,
     ["James", "Ethan", "Noah", "Liam", "Mason", "Olivia", "Emma", "Ava", "Sophia", "Mia"],
     ["Smith", "Johnson", "Brown", "Miller", "Davis", "Garcia", "Wilson", "Moore"], "+1"),
    ("United Kingdom", ["London", "Manchester", "Leeds"], 0.12,
     ["Oliver", "Harry", "George", "Jack", "Amelia", "Isla", "Emily", "Grace"],
     ["Taylor", "Evans", "Thomas", "Roberts", "Walker", "Wright", "Hughes"], "+44"),
    ("Canada", ["Toronto", "Vancouver"], 0.08,
     ["Lucas", "Logan", "Benjamin", "Charlotte", "Chloe", "Zoe"], ["Tremblay", "Martin", "Roy", "Campbell", "Clark"], "+1"),
    ("United Arab Emirates", ["Dubai", "Abu Dhabi"], 0.08,
     ["Omar", "Yusuf", "Hamza", "Fatima", "Aisha", "Layla", "Zara"], ["Al Mansoori", "Haddad", "Rahman", "Farouk", "Saleh"],
     "+971"),
    ("Australia", ["Sydney", "Melbourne"], 0.1,
     ["William", "Jack", "Thomas", "Charlotte", "Matilda", "Ruby", "Ella"], ["Wilson", "Anderson", "White", "Kelly", "Young"],
     "+61"),
]
FEMALE = {"Priya", "Ananya", "Diya", "Saanvi", "Meera", "Kavya", "Neha", "Riya", "Sana", "Olivia", "Emma", "Ava",
          "Sophia", "Mia", "Amelia", "Isla", "Emily", "Grace", "Charlotte", "Chloe", "Zoe", "Fatima", "Aisha", "Layla",
          "Zara", "Matilda", "Ruby", "Ella"}
STREETS = ["Park Road", "Station Road", "Lake View", "Hill Street", "Market Lane", "Garden Avenue", "River Side",
           "Main Street", "Church Road", "Maple Drive"]

# category -> (relative popularity, [(item, typical price)])
CATALOG = {
    "Electronics": (0.22, [("Headphones", 120), ("Smartphone", 650), ("Laptop", 1100), ("Smartwatch", 250),
                           ("Speaker", 90), ("Power Bank", 40), ("Tablet", 420)]),
    "Home & Kitchen": (0.2, [("Air Fryer", 110), ("Blender", 60), ("Coffee Maker", 85), ("Cookware Set", 140),
                             ("Vacuum Cleaner", 230), ("Electric Kettle", 35)]),
    "Fashion": (0.24, [("Jacket", 95), ("Shoes", 80), ("Sweater", 55), ("Sunglasses", 45), ("Backpack", 60),
                       ("Jeans", 50)]),
    "Sports & Fitness": (0.12, [("Yoga Mat", 30), ("Dumbbells", 70), ("Running Shoes", 110), ("Bike Helmet", 55),
                                ("Tennis Racket", 120)]),
    "Furniture": (0.07, [("Office Chair", 220), ("Desk", 300), ("Bookshelf", 150), ("Sofa", 900), ("Mattress", 650)]),
    "Beauty": (0.15, [("Perfume", 70), ("Skincare Kit", 45), ("Hair Dryer", 60), ("Makeup Set", 40)]),
}
SEASONALITY = {1: 0.85, 2: 0.8, 3: 0.9, 4: 0.95, 5: 1.0, 6: 0.95, 7: 1.0, 8: 1.05, 9: 1.0, 10: 1.15, 11: 1.45,
               12: 1.6}


def _ask_password(prompt: str = "Password: ") -> str:
    while True:
        password = getpass.getpass(prompt)
        problems = password_problems(password)
        if problems:
            print("Password needs " + ", ".join(problems) + ".")
            continue
        if getpass.getpass("Repeat password: ") != password:
            print("Passwords do not match.")
            continue
        return password


def ensure_mysql_database(url: str) -> None:
    """Create the MySQL database named in DATABASE_URL if it doesn't exist yet (no mysql CLI needed)."""
    import re

    from sqlalchemy import create_engine, make_url, text

    parsed = make_url(url)
    if not parsed.get_backend_name().startswith("mysql") or not parsed.database:
        return
    if not re.fullmatch(r"[A-Za-z0-9_]+", parsed.database):
        sys.exit("Use only letters, numbers and underscores in the MySQL database name.")
    server = create_engine(parsed.set(database=""))
    with server.begin() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{parsed.database}` CHARACTER SET utf8mb4"))
    server.dispose()


def init_db() -> None:
    ensure_mysql_database(settings.database_url())
    engine = db.get_engine()
    print(f"Database ready: {engine.url.render_as_string(hide_password=True)}")


def create_admin(username: str | None = None) -> None:
    engine = db.get_engine()
    username = (username or input("Admin username: ")).strip()
    if db.username_taken(engine, username):
        sys.exit(f"User '{username}' already exists.")
    db.create_admin(engine, username, hash_password(_ask_password()))
    print(f"Admin '{username}' created.")


def reset_password(username: str) -> None:
    engine = db.get_engine()
    if not db.set_password_by_username(engine, username, hash_password(_ask_password("New password: "))):
        sys.exit(f"No user named '{username}'.")
    print("Password updated.")


def _random_datetime(rng: np.random.Generator, day: date) -> datetime:
    hour = int(rng.choice(np.arange(8, 23), p=_hour_weights()))
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=hour, minutes=int(rng.integers(0, 60)))


def _hour_weights() -> np.ndarray:
    w = np.array([1, 2, 3, 3, 4, 4, 3, 3, 3, 4, 6, 8, 8, 6, 3], dtype=float)
    return w / w.sum()


def seed_demo(n_customers: int = 400, months: int = 24, seed: int = 42, today: date | None = None, quiet: bool = False) -> dict:
    """Fill an empty database with a reproducible synthetic dataset.

    Customers sign up over ``months`` months (growing over time). Each has a
    hidden engagement level that drives how often they buy, whether they
    join a membership and when they lapse, so the analytics have real
    patterns to find.
    """
    if today is None:  # real run (tests pass their own engine and date)
        ensure_mysql_database(settings.database_url())
    engine = db.get_engine()
    if db.count_rows(engine)["customers"]:
        sys.exit("The database already has customers. Delete data/cms.db first to reseed.")
    rng = np.random.default_rng(seed)
    today = today or date.today()
    start = today - timedelta(days=30 * months)
    if not db.username_taken(engine, DEMO_ADMIN[0]):
        db.create_admin(engine, DEMO_ADMIN[0], hash_password(DEMO_ADMIN[1]))
    password_hash = hash_password(DEMO_PASSWORD)

    weights = np.array([r[2] for r in REGIONS])
    weights /= weights.sum()
    categories = list(CATALOG)
    cat_p = np.array([CATALOG[c][0] for c in categories])
    cat_p /= cat_p.sum()

    # Sign-ups grow over time: sample day offsets from a rising density.
    span = (today - start).days
    offsets = np.sort((rng.power(1.6, n_customers) * span).astype(int))

    purchase_rows: list[dict] = []
    membership_rows: list[dict] = []
    used_usernames: set[str] = set()
    for i, offset in enumerate(offsets):
        country, cities, _, firsts, lasts, prefix = REGIONS[int(rng.choice(len(REGIONS), p=weights))]
        first, last = str(rng.choice(firsts)), str(rng.choice(lasts))
        gender = "Female" if first in FEMALE else "Male"
        if rng.random() < 0.03:
            gender = "Other"
        username = f"{first.lower()}{i + 1}"
        used_usernames.add(username)
        joined_day = start + timedelta(days=int(offset))
        joined = _random_datetime(rng, joined_day)
        age = int(np.clip(rng.normal(36, 11), 18, 75))
        dob = date(today.year - age - 1, int(rng.integers(1, 13)), int(rng.integers(1, 29)))  # age is `age` or `age`+1
        customer_id = db.register_customer(
            engine,
            username=username,
            password_hash=password_hash,
            created_at=joined,
            name=f"{first} {last}",
            email=f"{first.lower()}.{last.lower().replace(' ', '')}{i + 1}@example.com",
            phone=f"{prefix} {rng.integers(10**8, 10**9)}",
            address=f"{rng.integers(1, 250)} {rng.choice(STREETS)}",
            gender=gender,
            dob=dob,
            city=str(rng.choice(cities)),
            country=country,
        )

        # Hidden behaviour: engagement drives frequency, spend, membership and churn.
        engagement = float(rng.lognormal(0, 0.7))
        purchases_per_month = 0.55 * engagement * (1.15 if 25 <= age <= 44 else 0.9)
        lifetime_days = int(rng.exponential(320 * min(engagement, 3)) + 30)
        active_until = min(today, joined_day + timedelta(days=lifetime_days))
        favourite = int(rng.choice(len(categories), p=cat_p))

        tier = None
        if rng.random() < min(0.85, 0.2 + 0.25 * engagement):
            tier = str(rng.choice(settings.TIERS, p=[0.5, 0.32, 0.18] if engagement < 1.5 else [0.25, 0.4, 0.35]))
            plan_start = joined_day + timedelta(days=int(rng.integers(0, 60)))
            while plan_start <= today:
                duration = str(rng.choice(list(settings.DURATIONS), p=[0.25, 0.3, 0.2, 0.2, 0.05]))
                price, tax = db.plan_quote(tier, duration)
                end = plan_start + timedelta(days=settings.DURATIONS[duration] - 1)
                membership_rows.append(dict(
                    customer_id=customer_id, tier=tier, duration=duration, started_on=plan_start, expires_on=end,
                    price=price, tax=tax, created_at=_random_datetime(rng, plan_start),
                ))
                # Engaged members renew; lapsed customers stop renewing.
                if end >= active_until or rng.random() > 0.55 + 0.1 * min(engagement, 3):
                    break
                plan_start = end + timedelta(days=1)
        member_windows = [(m["started_on"], m["expires_on"], m["tier"]) for m in membership_rows
                          if m["customer_id"] == customer_id]

        day = joined_day
        first = rng.random() < 0.8  # most people buy something soon after signing up
        while day <= active_until:
            month_rate = purchases_per_month * SEASONALITY[day.month] * (1.25 if member_windows else 1.0)
            gap = rng.integers(0, 15) if first else max(1, int(rng.exponential(30 / max(month_rate, 0.02))))
            first = False
            day = day + timedelta(days=int(gap))
            if day > active_until:
                break
            cat_idx = favourite if rng.random() < 0.45 else int(rng.choice(len(categories), p=cat_p))
            category = categories[cat_idx]
            item, base = CATALOG[category][1][int(rng.integers(len(CATALOG[category][1])))]
            gross = round(float(base * rng.uniform(0.8, 1.25)), 2)
            active_tier = next((t for s, e, t in member_windows if s <= day <= e), "None")
            discount_rate = settings.TIER_DISCOUNT[active_tier] + (0.1 if day.month in (11, 12) and rng.random() < 0.4 else 0)
            discount = round(gross * discount_rate, 2)
            purchase_rows.append(dict(
                customer_id=customer_id, item=item, category=category, amount=round(gross - discount, 2),
                discount=discount, purchased_at=_random_datetime(rng, day),
            ))

    db.add_memberships_bulk(engine, membership_rows)
    db.add_purchases_bulk(engine, purchase_rows)
    counts = db.count_rows(engine)
    if not quiet:
        print(
            f"Demo data created: {counts['customers']} customers, {counts['purchases']} purchases, "
            f"{counts['memberships']} membership plans.\n"
            f"Log in as admin / {DEMO_ADMIN[1]} or as any customer (e.g. {sorted(used_usernames)[0]} / {DEMO_PASSWORD}).\n"
            "These are demo passwords: change them (reset-password) before sharing the app."
        )
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m cms.manage")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="create the database tables")
    p = sub.add_parser("create-admin", help="create an admin account")
    p.add_argument("--username")
    p = sub.add_parser("seed-demo", help="fill an empty database with demo customers, purchases and memberships")
    p.add_argument("--customers", type=int, default=400)
    p.add_argument("--months", type=int, default=24)
    p.add_argument("--seed", type=int, default=42)
    p = sub.add_parser("reset-password", help="set a new password for any user")
    p.add_argument("username")
    args = parser.parse_args(argv)
    if args.command == "init-db":
        init_db()
    elif args.command == "create-admin":
        create_admin(args.username)
    elif args.command == "seed-demo":
        seed_demo(args.customers, args.months, args.seed)
    else:
        reset_password(args.username)


if __name__ == "__main__":
    main()
