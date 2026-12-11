"""Send an email to Aarush through Gmail (free). Used by the GitHub Actions.

Env: GMAIL_USER, GMAIL_APP_PASSWORD, optional NOTIFY_TO (defaults to GMAIL_USER).
If the Gmail secrets are not set, the message is printed to the Action log instead.
"""
import os
import smtplib
import sys
from email.message import EmailMessage


def send(subject, body):
    user = os.environ.get("GMAIL_USER", "").strip()
    pw = os.environ.get("GMAIL_APP_PASSWORD", "").replace(" ", "").strip()
    to = os.environ.get("NOTIFY_TO", "").strip() or user
    print(f"--- {subject}\n{body}")
    if not (user and pw):
        print("(Gmail secrets not set: email skipped)")
        return
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"Think Like Me bot <{user}>"
    msg["To"] = to
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as s:
        s.login(user, pw)
        s.send_message(msg)
    print(f"(emailed {to})")


if __name__ == "__main__":
    send(sys.argv[1], sys.stdin.read())
