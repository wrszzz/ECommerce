"""Send ONE email at a time, only when the user presses Send in the app."""

from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from .config import Settings


class MailError(RuntimeError):
    pass


def build_message(settings: Settings, to: str, subject: str, body: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.sender_name, settings.smtp_user))
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    return msg


def send_email(settings: Settings, to: str, subject: str, body: str) -> None:
    if not settings.has_email:
        raise MailError("还没有设置发件邮箱（.env 里的 SMTP_USER / SMTP_PASSWORD）")
    msg = build_message(settings, to, subject, body)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as s:
            s.starttls()
            s.login(settings.smtp_user, settings.smtp_password)
            s.send_message(msg)
    except smtplib.SMTPAuthenticationError as e:
        raise MailError("邮箱登录失败：Gmail 需要用“应用专用密码”，不是平时的登录密码") from e
    except (smtplib.SMTPException, OSError) as e:
        raise MailError(f"发送失败：{e}") from e
