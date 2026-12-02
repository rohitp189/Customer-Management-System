"""Customer Management System: Streamlit entry point.

Run with:  streamlit run app.py
"""

import streamlit as st

from ui import admin_pages, auth_pages, customer_pages
from ui.common import log_out, logged_in, role

st.set_page_config(page_title="Customer Management System", page_icon=":material/storefront:", layout="wide")


def logout_page() -> None:
    log_out()
    st.rerun()


home = st.Page(auth_pages.home_page, title="Home", icon=":material/home:", default=not logged_in())

if not logged_in():
    pages = {
        "": [home],
        "Account": [
            st.Page(auth_pages.login_page, title="Log in", icon=":material/login:"),
            st.Page(auth_pages.register_page, title="Register", icon=":material/person_add:"),
            st.Page(auth_pages.forgot_password_page, title="Forgot password", icon=":material/password:"),
            st.Page(auth_pages.forgot_username_page, title="Forgot username", icon=":material/badge:"),
        ],
    }
elif role() == "admin":
    pages = {
        "Analytics": [
            st.Page(admin_pages.overview_page, title="Overview", icon=":material/monitoring:", default=True),
            st.Page(admin_pages.segments_page, title="Segments & retention", icon=":material/donut_small:"),
            st.Page(admin_pages.memberships_page, title="Memberships", icon=":material/card_membership:"),
        ],
        "Manage": [st.Page(admin_pages.customers_page, title="Customers", icon=":material/groups:")],
        "Account": [home, st.Page(logout_page, title="Log out", icon=":material/logout:")],
    }
else:
    pages = {
        "My account": [
            st.Page(customer_pages.dashboard_page, title="My dashboard", icon=":material/dashboard:", default=True),
            st.Page(customer_pages.membership_page, title="Membership", icon=":material/card_membership:"),
            st.Page(customer_pages.profile_page, title="Profile & security", icon=":material/manage_accounts:"),
        ],
        "Session": [home, st.Page(logout_page, title="Log out", icon=":material/logout:")],
    }

if logged_in():
    with st.sidebar:
        st.markdown(f"Signed in as **{st.session_state.display_name}**")
        st.caption("Administrator" if role() == "admin" else f"@{st.session_state.username}")

st.navigation(pages).run()
