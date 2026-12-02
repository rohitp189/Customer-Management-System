"""Pages for logged-in customers. Every query is scoped to the session's own customer id."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from cms import analytics, db, settings
from cms.auth import (
    check_password,
    hash_password,
    password_problems,
    valid_email,
    valid_phone,
)

from . import charts
from .common import (
    CSS,
    data_changed,
    engine,
    esc,
    log_out,
    money,
    require,
    tier_badge,
    today,
)


def _me() -> int:
    require("customer")
    return int(st.session_state.customer_id)

def _membership_state(customer_id: int) -> tuple[dict | None, str, int | None]:
    m = db.current_membership(engine(), customer_id)
    if not m:
        return None, "None", None
    days = (m["expires_on"] - today()).days
    return m, ("Active" if days >= 0 else "Expired"), days

def dashboard_page() -> None:
    customer_id = _me()
    st.markdown(CSS, unsafe_allow_html=True)
    customer = db.get_customer(engine(), customer_id)
    m, status, days = _membership_state(customer_id)
    st.markdown(
        f"<h1>Welcome, {esc(customer['name'].split()[0])} {tier_badge(m['tier'] if m else None, status)}</h1>",
        unsafe_allow_html=True,
    )
    if m and status == "Active" and days <= 10:
        st.warning(f"Your {m['tier']} membership ends in {days} day(s). Renew it under **Membership**.")

    purchases = db.customer_purchases(engine(), customer_id)
    s = analytics.personal_summary(purchases)
    c = st.columns(4)
    c[0].metric("Total spent", money(s["spent"]), border=True)
    c[1].metric("Total saved", money(s["saved"]), border=True)
    c[2].metric("Orders", s["orders"], border=True)
    c[3].metric("Average order", money(s["avg_order"]), border=True)

    if purchases.empty:
        st.info("No purchases yet. Your spending charts will appear here after your first order.")
        return
    left, right = st.columns([3, 2])
    with left, st.container(border=True):
        st.plotly_chart(charts.personal_trend(purchases), width="stretch")
    with right, st.container(border=True):
        st.plotly_chart(charts.personal_categories(purchases), width="stretch")

    st.subheader("Purchase history")
    st.dataframe(
        purchases.drop(columns="id"),
        hide_index=True,
        column_config={
            "purchased_at": st.column_config.DatetimeColumn("Date", format="D MMM YYYY, HH:mm"),
            "item": "Item",
            "category": "Category",
            "amount": st.column_config.NumberColumn("Paid", format="$%.2f"),
            "discount": st.column_config.NumberColumn("Saved", format="$%.2f"),
        },
    )
    st.download_button("Download as CSV", purchases.drop(columns="id").to_csv(index=False), "my_purchases.csv",
                       "text/csv", icon=":material/download:")

def profile_page() -> None:
    customer_id = _me()
    e = engine()
    customer = db.get_customer(e, customer_id)
    st.title("Profile and security")
    st.caption(f"Username **{st.session_state.username}** · Customer #{customer_id} · "
               f"Member since {customer['created_at']:%d %b %Y}")

    with st.form("profile_form"):
        c1, c2 = st.columns(2)
        name = c1.text_input("Full name", customer["name"])
        email = c2.text_input("Email", customer["email"])
        phone = c1.text_input("Phone", customer["phone"])
        address = c2.text_input("Street address", customer["address"] or "")
        city = c1.text_input("City", customer["city"] or "")
        country = c2.text_input("Country", customer["country"] or "")
        saved = st.form_submit_button("Save changes", type="primary")
    if saved:
        if not all([name.strip(), email.strip(), phone.strip()]):
            st.error("Name, email and phone are required.")
        elif not valid_email(email):
            st.error("Enter a valid email address.")
        elif not valid_phone(phone):
            st.error("Enter a valid phone number.")
        elif db.email_taken(e, email, exclude_customer_id=customer_id):
            st.error("Another account already uses that email.")
        else:
            db.update_customer(e, customer_id, name=name.strip(), email=email, phone=phone.strip(),
                               address=address.strip(), city=city.strip(), country=country.strip())
            st.session_state.display_name = name.strip()
            data_changed()
            st.success("Details saved.")

    st.subheader("Change password")
    with st.form("password_form", clear_on_submit=True):
        current = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        changed = st.form_submit_button("Change password")
    if changed:
        user = db.get_user_by_id(e, st.session_state.user_id)
        problems = password_problems(new)
        if not check_password(current, user["password_hash"]):
            st.error("Your current password is wrong.")
        elif problems:
            st.error("New password needs " + ", ".join(problems) + ".")
        elif new != confirm:
            st.error("New passwords do not match.")
        elif check_password(new, user["password_hash"]):
            st.error("Choose a password you haven't been using.")
        else:
            db.set_password(e, user["id"], hash_password(new))
            st.success("Password changed.")

    st.subheader("Delete account")
    with st.expander("Permanently delete my account and purchase history"):
        st.warning("This cannot be undone.")
        with st.form("delete_form"):
            password = st.text_input("Enter your password to confirm", type="password")
            sure = st.checkbox("I understand my account and history will be deleted")
            delete = st.form_submit_button("Delete my account", type="primary")
        if delete:
            user = db.get_user_by_id(e, st.session_state.user_id)
            if not sure or not check_password(password, user["password_hash"]):
                st.error("Tick the box and enter your correct password.")
            else:
                db.delete_customer(e, customer_id)
                data_changed()
                log_out()
                st.rerun()

def plans_table() -> pd.DataFrame:
    rows = []
    for tier, prices in settings.PLAN_PRICES.items():
        row = {"Plan": tier, "Discount": f"{settings.TIER_DISCOUNT[tier]:.0%}"}
        row.update({d: f"${p:,}" for d, p in prices.items()})
        rows.append(row)
    return pd.DataFrame(rows)

@st.dialog("Confirm membership")
def _checkout(customer_id: int, tier: str, duration: str) -> None:
    price, tax = db.plan_quote(tier, duration)
    st.markdown(f"**{tier}** plan for **{duration.lower()}**")
    st.write(f"Price: {money(price)}  \nTax ({settings.TAX_RATE:.0%}): {money(tax)}  \n**Total: {money(price + tax)}**")
    st.caption("Demo checkout: no payment details are collected and nothing is charged.")
    if st.button("Confirm", type="primary"):
        plan = db.buy_membership(engine(), customer_id, tier, duration, today())
        data_changed()
        st.session_state.membership_msg = (
            f"{tier} membership active from {plan['started_on']:%d %b %Y} to {plan['expires_on']:%d %b %Y}."
        )
        st.rerun()

def membership_page() -> None:
    customer_id = _me()
    st.markdown(CSS, unsafe_allow_html=True)
    st.title("Membership")
    if msg := st.session_state.pop("membership_msg", None):
        st.success(msg)
    m, status, days = _membership_state(customer_id)

    if m:
        with st.container(border=True):
            st.markdown(f"### {tier_badge(m['tier'], status)}", unsafe_allow_html=True)
            if status == "Active":
                st.write(f"Valid until **{m['expires_on']:%d %b %Y}** ({days} days left).")
                st.progress(min(1.0, max(0.0, days / settings.DURATIONS[m["duration"]])))
                st.markdown("\n".join(f"- {b}" for b in settings.TIER_BENEFITS[m["tier"]]))
            else:
                st.write(f"Expired on **{m['expires_on']:%d %b %Y}**. Pick a plan below to rejoin.")
    else:
        st.info("You don't have a membership yet. Members save up to 30% on every purchase.")

    st.subheader("Plans")
    st.dataframe(plans_table(), hide_index=True)
    with st.form("buy_form"):
        c1, c2 = st.columns(2)
        default_tier = settings.TIERS.index(m["tier"]) if m else 0
        tier = c1.selectbox("Plan", settings.TIERS, index=default_tier)
        duration = c2.selectbox("Duration", list(settings.DURATIONS), index=3)
        label = "Renew or change plan" if m and status == "Active" else "Buy membership"
        go = st.form_submit_button(label, type="primary")
    if m and status == "Active":
        st.caption("Renewing the same plan adds time after your current end date. A different plan starts today.")
    if go:
        _checkout(customer_id, tier, duration)

    history = db.membership_history(engine(), customer_id)
    if not history.empty:
        st.subheader("History")
        st.dataframe(history, hide_index=True, column_config={
            "tier": "Plan", "duration": "Duration",
            "started_on": st.column_config.DateColumn("Start"), "expires_on": st.column_config.DateColumn("End"),
            "price": st.column_config.NumberColumn("Price", format="$%.2f"),
            "tax": st.column_config.NumberColumn("Tax", format="$%.2f"),
        })

