"""Session, data and layout helpers shared by all pages."""

from __future__ import annotations

import html
from datetime import date

import pandas as pd
import streamlit as st

from cms import db

SESSION_KEYS = ("user_id", "username", "role", "customer_id", "display_name")


@st.cache_resource
def engine():
    return db.get_engine()


@st.cache_data(ttl=300, show_spinner=False)
def frames() -> dict[str, pd.DataFrame]:
    """All analysis data, cached for 5 minutes (cleared after every write)."""
    return db.load_frames(engine())


def data_changed() -> None:
    frames.clear()


def today() -> date:
    return date.today()


def logged_in() -> bool:
    return st.session_state.get("user_id") is not None


def role() -> str | None:
    return st.session_state.get("role")


def log_in(user: dict) -> None:
    st.session_state.user_id = user["id"]
    st.session_state.username = user["username"]
    st.session_state.role = user["role"]
    st.session_state.customer_id = user["customer_id"]
    name = "Admin"
    if user["customer_id"]:
        customer = db.get_customer(engine(), user["customer_id"])
        name = customer["name"] if customer else user["username"]
    st.session_state.display_name = name


def log_out() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def require(role_name: str) -> None:
    """Stop the page unless the logged-in user has this role (defence in depth)."""
    if role() != role_name:
        st.error("You don't have access to this page.")
        st.stop()


def header(title: str, subtitle: str | None = None) -> None:
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def esc(value) -> str:
    """Escape user data before it goes into HTML."""
    return html.escape("" if value is None else str(value))


def money(value: float) -> str:
    return f"${value:,.2f}"


def tier_badge(tier: str | None, status: str = "Active") -> str:
    colors = {"Gold": "#D4A017", "Premium": "#6A3FB5", "Basic": "#6D8196"}
    if not tier or tier == "None":
        return '<span class="badge" style="background:#CBD5E1;color:#1f2937">No membership</span>'
    color = colors.get(tier, "#6D8196") if status == "Active" else "#94A3B8"
    label = esc(tier) + ("" if status == "Active" else " (expired)")
    return f'<span class="badge" style="background:{color}">{label}</span>'


CSS = """
<style>
.badge {display:inline-block;padding:2px 10px;border-radius:999px;color:#fff;font-size:0.8rem;font-weight:600;
        vertical-align:middle}
.hero {padding:1.6rem 1.8rem;border-radius:14px;background:linear-gradient(120deg,#4169E1 0%,#2b4bb0 100%);color:#fff;
       margin-bottom:1rem}
.hero h1 {color:#fff;margin:0 0 .4rem 0;font-size:2.1rem}
.hero p {margin:0;opacity:.92;font-size:1.05rem}
.insight {padding:.55rem .9rem;border-left:4px solid #4169E1;background:rgba(65,105,225,.07);border-radius:6px;
          margin-bottom:.45rem}
</style>
"""
