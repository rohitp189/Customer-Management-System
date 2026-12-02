"""Outgoing email for password-reset codes and username reminders.

``EMAIL_BACKEND=console`` (the default) prints the message in the terminal
that runs Streamlit, which is handy for local demos. ``EMAIL_BACKEND=smtp``
sends it through the SMTP server configured in ``.env``.
"""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from .settings import email_settings

log = logging.getLogger("cms.mail")


def send_mail(to: str, subject: str, body: str) -> None:
    cfg = email_settings()
    if cfg["backend"] != "smtp":
        print(f"\n--- email (console backend) ---\nTo: {to}\nSubject: {subject}\n\n{body}\n-------------------------------\n",
              flush=True)
        return
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg["sender"], to, subject
    msg.set_content(body)
    with smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=15) as smtp:
        smtp.starttls()
        if cfg["user"]:
            smtp.login(cfg["user"], cfg["password"])
        smtp.send_message(msg)
    log.info("Sent '%s' email", subject)
