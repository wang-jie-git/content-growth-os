"""Outbound transactional email. Credentials stay deployment-owned."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.errors import ProviderError

log = logging.getLogger("cgos.email")


def send_password_reset_email(*, to_email: str, link: str) -> None:
    """Deliver a reset link over SMTP; dev without SMTP logs a local-only warning."""
    settings = get_settings()
    if not settings.smtp_host:
        if settings.app_env == "prod":
            raise ProviderError("邮件服务未配置，无法发送重置链接")
        log.warning("password reset link (dev, SMTP not configured): %s", link)
        return

    message = EmailMessage()
    message["Subject"] = "远山如 · 重置密码"
    message["From"] = settings.smtp_from
    message["To"] = to_email
    message.set_content(
        "你请求重置远山如内容增长系统的密码。\n\n"
        f"请在 30 分钟内打开这个链接：{link}\n\n"
        "如果这不是你本人操作，请忽略这封邮件。\n"
    )

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            if settings.smtp_use_tls:
                client.starttls()
            if settings.smtp_user:
                client.login(settings.smtp_user, settings.smtp_password)
            client.send_message(message)
    except Exception as exc:
        log.warning("password reset email failed: %s", type(exc).__name__)
        raise ProviderError("重置邮件发送失败，请稍后重试") from exc
