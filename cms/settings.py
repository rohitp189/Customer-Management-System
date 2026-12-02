"""Project paths and runtime settings.

Settings come from environment variables, optionally loaded from a ``.env``
file in the project root (see ``.env.example``). Nothing secret lives in the
code.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"

load_dotenv(ROOT / ".env")

# Membership plans: price in dollars per duration.
DURATIONS = {"1 Month": 30, "3 Months": 90, "6 Months": 180, "1 Year": 365, "2 Years": 730}
PLAN_PRICES = {
    "Basic": {"1 Month": 30, "3 Months": 70, "6 Months": 120, "1 Year": 200, "2 Years": 380},
    "Premium": {"1 Month": 50, "3 Months": 120, "6 Months": 220, "1 Year": 400, "2 Years": 750},
    "Gold": {"1 Month": 100, "3 Months": 230, "6 Months": 450, "1 Year": 800, "2 Years": 1500},
}
TIERS = list(PLAN_PRICES)
TAX_RATE = 0.15
TIER_DISCOUNT = {"None": 0.0, "Basic": 0.05, "Premium": 0.15, "Gold": 0.30}
TIER_BENEFITS = {
    "Basic": ["5% off every purchase", "Member-only promotions", "Loyalty points on every order"],
    "Premium": ["15% off every purchase", "Early access to sales", "Double loyalty points", "Priority support"],
    "Gold": ["30% off every purchase", "Free delivery", "Triple loyalty points", "Early access to new launches"],
}

# Login protection
MAX_FAILED_LOGINS = 5
LOCKOUT_MINUTES = 15

# Password reset codes
RESET_CODE_MINUTES = 15
RESET_CODE_ATTEMPTS = 5


def database_url() -> str:
    """Return the SQLAlchemy database URL.

    Defaults to a local SQLite file so the project runs with zero setup.
    Set ``DATABASE_URL`` to use MySQL instead, for example
    ``mysql+mysqlconnector://cms_user:password@localhost:3306/customer_management``.
    """
    url = os.getenv("DATABASE_URL", "").strip()
    if url:
        return url
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{(DATA_DIR / 'cms.db').as_posix()}"


def email_settings() -> dict[str, str]:
    """SMTP settings for reset codes. ``EMAIL_BACKEND=console`` prints mails to the terminal."""
    return {
        "backend": os.getenv("EMAIL_BACKEND", "console").strip().lower(),
        "host": os.getenv("SMTP_HOST", ""),
        "port": os.getenv("SMTP_PORT", "587"),
        "user": os.getenv("SMTP_USER", ""),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "sender": os.getenv("EMAIL_FROM", os.getenv("SMTP_USER", "no-reply@cms.local")),
    }
