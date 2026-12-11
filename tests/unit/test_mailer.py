"""The mailer seam (implementation-plan.md 5.3): the message built, and a refused
login raised."""

import smtplib

import pytest

from seams.fakes import FakeMailer
from seams.mailer import SmtpMailer


class _Smtp:
    made: list["_Smtp"] = []
    refuse_login = False

    def __init__(self, host, port):
        self.host, self.port = host, port
        self.calls: list[tuple] = []
        _Smtp.made.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        self.calls.append(("starttls",))

    def login(self, user, password):
        if _Smtp.refuse_login:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
        self.calls.append(("login", user, password))

    def send_message(self, message):
        self.calls.append(("send", message))


@pytest.fixture(autouse=True)
def _reset():
    _Smtp.made = []
    _Smtp.refuse_login = False


def _mailer() -> SmtpMailer:
    return SmtpMailer(
        host="smtp.example.com", port=587, user="house@example.com", password="pw",
        transport=_Smtp,
    )


def test_the_message_is_built_and_sent_after_login():
    _mailer().send("leads@acme.example", "New lead", "Name: Dana\n")
    (smtp,) = _Smtp.made
    assert (smtp.host, smtp.port) == ("smtp.example.com", 587)
    assert [c[0] for c in smtp.calls] == ["starttls", "login", "send"]
    message = smtp.calls[2][1]
    assert message["To"] == "leads@acme.example"
    assert message["From"] == "house@example.com"
    assert message["Subject"] == "New lead"
    assert message.get_content() == "Name: Dana\n"


def test_a_refused_login_raises_an_os_error_and_sends_nothing():
    _Smtp.refuse_login = True
    with pytest.raises(OSError):
        _mailer().send("leads@acme.example", "New lead", "body")
    assert [c[0] for c in _Smtp.made[0].calls] == ["starttls"]


def test_built_from_the_smtp_settings(monkeypatch):
    for name, value in (("SMTP_HOST", "smtp.example.com"), ("SMTP_PORT", "2525"),
                        ("SMTP_USER", "house@example.com"), ("SMTP_PASS", "pw")):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("SMTP_FROM", raising=False)
    mailer = SmtpMailer.from_env()
    assert (mailer.host, mailer.port, mailer.from_addr) == (
        "smtp.example.com", 2525, "house@example.com",
    )


def test_the_fake_records_and_can_refuse():
    fake = FakeMailer()
    fake.send("a@b.example", "s", "b")
    assert fake.sent == [("a@b.example", "s", "b")]
    with pytest.raises(OSError):
        FakeMailer(fail=True).send("a@b.example", "s", "b")
