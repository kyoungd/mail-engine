"""Sending one email to an address (correction C4). The existing `Sender` addresses a
partner by id and is left as it is; a lead goes to an address the owner gave."""

import os
import smtplib
from collections.abc import Callable
from email.message import EmailMessage
from typing import Any, Protocol


class Mailer(Protocol):
    def send(self, to: str, subject: str, body: str) -> None:
        """Deliver one message, or raise OSError."""
        ...


class SmtpMailer:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        user: str,
        password: str,
        from_addr: str | None = None,
        transport: Callable[..., Any] = smtplib.SMTP,
    ) -> None:
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.from_addr = from_addr or user
        self._transport = transport

    @classmethod
    def from_env(cls) -> "SmtpMailer":
        return cls(
            host=os.environ["SMTP_HOST"],
            port=int(os.environ.get("SMTP_PORT") or 587),
            user=os.environ["SMTP_USER"],
            password=os.environ["SMTP_PASS"],
            from_addr=os.environ.get("SMTP_FROM") or None,
        )

    def send(self, to: str, subject: str, body: str) -> None:
        email = EmailMessage()
        email["From"] = self.from_addr
        email["To"] = to
        email["Subject"] = subject
        email.set_content(body)
        with self._transport(self.host, self.port) as smtp:
            smtp.starttls()
            smtp.login(self.user, self.password)
            smtp.send_message(email)
