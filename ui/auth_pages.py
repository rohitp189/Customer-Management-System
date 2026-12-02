"""Public pages: home, login, registration and account recovery."""

from __future__ import annotations

from datetime import date

import streamlit as st

from cms import db
from cms.auth import (
    hash_code,
    hash_password,
    new_reset_code,
    password_problems,
    valid_email,
    valid_phone,
    valid_username,
)
from cms.mailer import send_mail
from cms.settings import RESET_CODE_MINUTES

from .common import CSS, engine, log_in, logged_in

GENDERS = ["Female", "Male", "Other"]


def home_page() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        """
        <div class="hero">
          <h1>Customer Management System</h1>
          <p>Customer management and analytics for a retail business: profiles, purchases and memberships,
          with dashboards that turn the data into decisions.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    cols = st.columns(3)
    features = [
        (":material/monitoring:", "Business dashboard",
         "Revenue trends, month-to-date comparisons, category mix and plain-language insights."),
        (":material/groups:", "Customer segments",
         "RFM scoring sorts every customer into Champions, Loyal, At risk and more, with a suggested action."),
        (":material/calendar_month:", "Cohort retention",
         "See how many customers from each signup month keep buying over the following year."),
        (":material/card_membership:", "Memberships",
         "Basic, Premium and Gold plans with renewals, expiry alerts and a renewal call list."),
        (":material/person:", "Self-service accounts",
         "Customers see their own spending, update details, change password and manage their plan."),
        (":material/shield_lock:", "Secure by default",
         "bcrypt passwords, login lockout, one-time reset codes, parameterised SQL and no secrets in code."),
    ]
    for i, (icon, title, text) in enumerate(features):
        with cols[i % 3], st.container(border=True):
            st.markdown(f"#### {icon} {title}")
            st.write(text)
    if not logged_in():
        st.info("Log in from the sidebar, or create a customer account under **Register**.", icon=":material/login:")


def login_page() -> None:
    st.title("Log in")
    with st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Log in", type="primary")
    if submitted:
        if not username or not password:
            st.error("Enter your username and password.")
            return
        user, problem = db.authenticate(engine(), username, password)
        if not user:
            st.error(problem)
            return
        log_in(user)
        st.rerun()
    st.caption("Forgot something? Use **Forgot password** or **Forgot username** in the sidebar.")


def register_page() -> None:
    st.title("Create a customer account")
    if st.session_state.get("registered_as"):
        st.success(f"Account created. You can now log in as **{st.session_state.registered_as}**.")
        if st.button("Register another account"):
            del st.session_state["registered_as"]
            st.rerun()
        return
    with st.form("register_form"):
        c1, c2 = st.columns(2)
        username = c1.text_input("Username", help="3-30 letters, numbers, dots, dashes or underscores.")
        name = c2.text_input("Full name")
        email = c1.text_input("Email")
        phone = c2.text_input("Phone", placeholder="+91 98765 43210")
        gender = c1.selectbox("Gender", GENDERS, index=None, placeholder="Select")
        dob = c2.date_input("Date of birth", value=None, min_value=date(1900, 1, 1), max_value=date.today())
        address = st.text_input("Street address")
        c3, c4 = st.columns(2)
        city = c3.text_input("City")
        country = c4.text_input("Country")
        password = c3.text_input("Password", type="password")
        confirm = c4.text_input("Confirm password", type="password")
        st.caption("Passwords need 8+ characters with upper and lower case letters, a number and a special character.")
        submitted = st.form_submit_button("Create account", type="primary")
    if not submitted:
        return

    errors = []
    fields = dict(name=name.strip(), email=email.strip(), phone=phone.strip(), address=address.strip(),
                  gender=gender, dob=dob, city=city.strip(), country=country.strip())
    if not all([username.strip(), *fields.values()]):
        errors.append("Fill in every field.")
    if username and not valid_username(username):
        errors.append("Username can only use letters, numbers, dots, dashes and underscores (3-30 characters).")
    if email and not valid_email(email):
        errors.append("Enter a valid email address.")
    if phone and not valid_phone(phone):
        errors.append("Enter a valid phone number (digits, spaces and an optional leading +).")
    if dob and (date.today() - dob).days < 13 * 365:
        errors.append("You must be at least 13 years old.")
    problems = password_problems(password)
    if problems:
        errors.append("Password needs " + ", ".join(problems) + ".")
    if password != confirm:
        errors.append("Passwords do not match.")
    if not errors and db.username_taken(engine(), username):
        errors.append("That username is taken.")
    if not errors and db.email_taken(engine(), email):
        errors.append("An account with that email already exists. Try **Forgot username**.")
    if errors:
        for e in errors:
            st.error(e)
        return
    db.register_customer(engine(), username=username, password_hash=hash_password(password), **fields)
    st.session_state.registered_as = username.strip()
    st.rerun()


def forgot_password_page() -> None:
    st.title("Reset your password")
    state = st.session_state.setdefault("reset", {"step": 1, "user_id": None})

    if msg := st.session_state.pop("reset_done", None):
        st.success(msg)
    if state["step"] == 1:
        st.write("Enter your username or email. We'll email a 6-digit code to the address on your account.")
        with st.form("reset_request"):
            who = st.text_input("Username or email")
            sent = st.form_submit_button("Send code", type="primary")
        if sent and who.strip():
            e = engine()
            user = db.find_user_by_email(e, who) if "@" in who else db.get_user(e, who)
            if user and user["role"] == "customer":
                email = user.get("email") or db.get_customer(e, user["customer_id"])["email"]
                code = new_reset_code()
                db.create_reset_code(e, user["id"], hash_code(code))
                send_mail(email, "Your Customer Management System reset code",
                          f"Your password reset code is {code}. It expires in {RESET_CODE_MINUTES} minutes.\n"
                          "If you didn't ask for this, you can ignore this email.")
                state["user_id"] = user["id"]
            else:
                state["user_id"] = None  # same response either way, so accounts can't be discovered
            state["step"] = 2
            st.rerun()
        st.caption("Admins reset passwords with `python -m cms.manage reset-password USERNAME`.")
        return

    st.success("If that account exists, a code is on its way to the registered email. Check your inbox.")
    with st.form("reset_confirm"):
        code = st.text_input("6-digit code", max_chars=6)
        new = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        submitted = st.form_submit_button("Set new password", type="primary")
    if st.button("Start again"):
        st.session_state.reset = {"step": 1, "user_id": None}
        st.rerun()
    if submitted:
        problems = password_problems(new)
        if problems:
            st.error("Password needs " + ", ".join(problems) + ".")
        elif new != confirm:
            st.error("Passwords do not match.")
        elif not state["user_id"] or not db.use_reset_code(engine(), state["user_id"], code):
            st.error("That code is wrong or has expired. Codes allow 5 tries; request a new one if needed.")
        else:
            db.set_password(engine(), state["user_id"], hash_password(new))
            st.session_state.reset = {"step": 1, "user_id": None}
            st.session_state.reset_done = "Password changed. You can log in now."
            st.rerun()


def forgot_username_page() -> None:
    st.title("Forgot your username?")
    st.write("Enter the email you registered with and we'll send your username to it.")
    with st.form("forgot_username"):
        email = st.text_input("Email")
        sent = st.form_submit_button("Email my username", type="primary")
    if sent:
        if not valid_email(email):
            st.error("Enter a valid email address.")
            return
        user = db.find_user_by_email(engine(), email)
        if user:
            send_mail(user["email"], "Your Customer Management System username", f"Your username is: {user['username']}")
        st.success("If an account uses that email, we've sent the username to it.")
