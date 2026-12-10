"""Fault email notifications; SMTP credentials stay on the controller, never in web replies."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
from email.message import EmailMessage
from getpass import getpass
import json
import logging
import os
from pathlib import Path
import re
import smtplib
import socket
import stat
import threading
import time
from typing import Callable

from controller import _save_json

ALERT_EVENTS = ("FAULT", "GARDEN FAULT", "STATION FAULT")
BATCH_SECONDS = 15
COOLDOWN_SECONDS = 60
MAX_PENDING = 50
MAX_RECIPIENTS = 10
SEND_TIMEOUT = 10
EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,255}\.[A-Za-z]{2,63}")


def smtp_path(config: Path) -> Path:
    return config.with_name(config.name + ".smtp.json")


def notify_path(config: Path) -> Path:
    return config.with_name(config.name + ".notify.json")


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    security: str
    username: str
    password: str
    sender: str


@dataclass(frozen=True)
class NotifyConfig:
    enabled: bool = True
    recipients: tuple[str, ...] = ()


def validate_recipient(value: object) -> str:
    if not isinstance(value, str) or not EMAIL_PATTERN.fullmatch(value.strip()):
        raise ValueError("Enter a valid email address.")
    return value.strip()


def decode_smtp(data: object) -> SmtpConfig:
    if (
        not isinstance(data, dict)
        or set(data) != {"version", "host", "port", "security", "username", "password", "sender"}
        or data["version"] != 1
    ):
        raise ValueError("SMTP settings must contain version 1 with host, port, security, username, password and sender.")
    host, port, security = data["host"], data["port"], data["security"]
    username, password, sender = data["username"], data["password"], data["sender"]
    if not isinstance(host, str) or not host.strip():
        raise ValueError("An SMTP host is required.")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("The SMTP port must be between 1 and 65535.")
    if security not in ("ssl", "starttls", "none"):
        raise ValueError("SMTP security must be ssl, starttls or none.")
    if not isinstance(username, str) or not isinstance(password, str):
        raise ValueError("SMTP username and password must be text; both may be empty for open relays.")
    if bool(username) != bool(password):
        raise ValueError("Provide both an SMTP username and password, or neither.")
    return SmtpConfig(host.strip(), port, security, username, password, validate_recipient(sender))


def load_smtp(path: Path) -> SmtpConfig:
    details = path.lstat()
    if not stat.S_ISREG(details.st_mode) or details.st_uid != os.getuid() or stat.S_IMODE(details.st_mode) & 0o077:
        raise ValueError("SMTP settings must be a regular file owned by this user with mode 0600.")
    return decode_smtp(json.loads(path.read_text(encoding="utf-8")))


def decode_notify(data: object) -> NotifyConfig:
    if (
        not isinstance(data, dict) or set(data) != {"version", "enabled", "recipients"}
        or data["version"] != 1 or type(data["enabled"]) is not bool
        or not isinstance(data["recipients"], list) or len(data["recipients"]) > MAX_RECIPIENTS
    ):
        raise ValueError(f"Notification settings need version 1, enabled and up to {MAX_RECIPIENTS} recipients.")
    recipients = tuple(validate_recipient(value) for value in data["recipients"])
    if len(set(recipients)) != len(recipients):
        raise ValueError("Each recipient can be added only once.")
    return NotifyConfig(data["enabled"], recipients)


def load_notify(path: Path) -> NotifyConfig:
    return decode_notify(json.loads(path.read_text(encoding="utf-8")))


def encode_notify(config: NotifyConfig) -> dict[str, object]:
    return {"version": 1, "enabled": config.enabled, "recipients": list(config.recipients)}


def send_email(smtp: SmtpConfig, recipients: tuple[str, ...], subject: str, body: str) -> None:
    message = EmailMessage()
    message["From"] = smtp.sender
    message["To"] = ", ".join(recipients)
    message["Subject"] = subject
    message.set_content(body)
    try:
        if smtp.security == "ssl":
            client = smtplib.SMTP_SSL(smtp.host, smtp.port, timeout=SEND_TIMEOUT)
        else:
            client = smtplib.SMTP(smtp.host, smtp.port, timeout=SEND_TIMEOUT)
        with client:
            if smtp.security == "starttls":
                client.starttls()
            if smtp.username:
                client.login(smtp.username, smtp.password)
            client.send_message(message)
    except (smtplib.SMTPException, OSError, ValueError) as error:
        # Never include credentials in logs or replies.
        raise OSError(f"Email could not be sent: {type(error).__name__}: {error}") from None


class Notifier:
    """Queued fault emails; observe() never blocks and failures never stop the controller."""

    def __init__(
        self, smtp: SmtpConfig | None, config: NotifyConfig,
        sender: Callable[[SmtpConfig, tuple[str, ...], str, str], None] = send_email,
        batch_seconds: float = BATCH_SECONDS, cooldown_seconds: float = COOLDOWN_SECONDS,
    ) -> None:
        self.smtp = smtp
        self.config = config
        self.sender = sender
        self.batch_seconds = batch_seconds
        self.cooldown_seconds = cooldown_seconds
        self.lock = threading.Lock()
        self.pending: list[str] = []
        self.worker: threading.Thread | None = None
        self.last_sent: str | None = None
        self.last_error = ""

    def observe(self, channel: int | None, name: str, event: str, reason: str) -> None:
        if event not in ALERT_EVENTS:
            return
        line = (f"{datetime.now().astimezone().isoformat(timespec='seconds')} "
                + (f"Station {channel + 1} " if isinstance(channel, int) else "")
                + f"{name}: {event} - {reason}")
        with self.lock:
            if self.smtp is None or not self.config.enabled or not self.config.recipients:
                return
            if len(self.pending) < MAX_PENDING:
                self.pending.append(line)
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._run, daemon=True)
                self.worker.start()

    def _run(self) -> None:
        delay = self.batch_seconds
        while True:
            time.sleep(delay)
            with self.lock:
                batch, self.pending = self.pending, []
                smtp, recipients = self.smtp, self.config.recipients
                if not batch or smtp is None or not recipients:
                    return
            subject = f"Garden sprinkler fault on {socket.gethostname()}"
            body = ("The garden sprinkler controller recorded:\n\n" + "\n".join(batch)
                    + "\n\nOutputs involved were commanded OFF where possible. "
                    "Check the phone interface or desktop for details and retry controls.")
            try:
                self.sender(smtp, recipients, subject, body)
            except OSError as error:
                logging.warning("Fault notification not sent: %s", error)
                with self.lock:
                    self.last_error = str(error)
            else:
                with self.lock:
                    self.last_sent = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    self.last_error = ""
            with self.lock:
                if not self.pending:
                    return
            delay = self.cooldown_seconds

    def set_recipients(self, config: NotifyConfig) -> None:
        with self.lock:
            self.config = config

    def send_test(self) -> None:
        """Synchronous test email; raises ValueError with the reason on failure."""
        with self.lock:
            smtp, recipients = self.smtp, self.config.recipients
        if smtp is None:
            raise ValueError("Configure SMTP with notifications.py credentials on the controller first.")
        if not recipients:
            raise ValueError("Add at least one recipient email address first.")
        try:
            self.sender(smtp, recipients,
                        f"Garden sprinkler test email from {socket.gethostname()}",
                        "This is a test. Fault notifications are working.")
        except OSError as error:
            with self.lock:
                self.last_error = str(error)
            raise ValueError(str(error)) from None
        with self.lock:
            self.last_sent = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.last_error = ""

    def status(self) -> dict[str, object]:
        with self.lock:
            return {
                "smtp_configured": self.smtp is not None,
                "sender": self.smtp.sender if self.smtp is not None else "",
                "enabled": self.config.enabled,
                "recipients": list(self.config.recipients),
                "last_sent": self.last_sent,
                "last_error": self.last_error,
                "alert_events": list(ALERT_EVENTS),
            }


def main() -> None:
    from service import DEFAULT_CONFIG

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("credentials", help="Prompt privately for SMTP server details")
    commands.add_parser("show", help="Show SMTP and recipient settings; never the password")
    commands.add_parser("test", help="Send a test email to the saved recipients now")
    args = parser.parse_args()
    config = args.config.expanduser()
    try:
        if args.command == "credentials":
            host = input("SMTP host (e.g. smtp.gmail.com): ").strip()
            port = int(input("SMTP port (e.g. 465 for SSL, 587 for STARTTLS): ").strip())
            security = input("Security - ssl, starttls or none: ").strip().lower()
            username = input("SMTP username (blank for an open relay): ").strip()
            password = getpass("SMTP password (hidden; blank for an open relay): ") if username else ""
            sender = input("Sender address (From): ").strip()
            saved = decode_smtp({"version": 1, "host": host, "port": port, "security": security,
                                 "username": username, "password": password, "sender": sender})
            _save_json(smtp_path(config), {
                "version": 1, "host": saved.host, "port": saved.port, "security": saved.security,
                "username": saved.username, "password": saved.password, "sender": saved.sender,
            })
            load_smtp(smtp_path(config))
            print("SMTP settings saved privately. Add recipient addresses in the phone app's Settings,"
                  " then restart the controller service.")
        elif args.command == "show":
            smtp = load_smtp(smtp_path(config)) if smtp_path(config).exists() else None
            notify = load_notify(notify_path(config)) if notify_path(config).exists() else NotifyConfig()
            print(json.dumps({
                "smtp": None if smtp is None else {
                    "host": smtp.host, "port": smtp.port, "security": smtp.security,
                    "username": smtp.username, "sender": smtp.sender,
                },
                "enabled": notify.enabled, "recipients": list(notify.recipients),
            }, indent=2))
        else:
            smtp = load_smtp(smtp_path(config))
            notify = load_notify(notify_path(config)) if notify_path(config).exists() else NotifyConfig()
            if not notify.recipients:
                raise ValueError("Add recipient addresses in the phone app's Settings first.")
            send_email(smtp, notify.recipients,
                       f"Garden sprinkler test email from {socket.gethostname()}",
                       "This is a test. Fault notifications are working.")
            print(f"Test email sent to: {', '.join(notify.recipients)}")
    except FileNotFoundError:
        parser.exit(1, "No SMTP settings saved. Run the credentials command first.\n")
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(1, f"Notification setup failed: {error}\n")


if __name__ == "__main__":
    main()
