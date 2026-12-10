"""Notification decoding, filtering, batching and test-send behaviour; no real SMTP."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from notifications import (
    NotifyConfig, Notifier, decode_notify, decode_smtp, encode_notify, load_notify,
    load_smtp, notify_path, smtp_path, validate_recipient,
)


def valid_smtp() -> dict[str, object]:
    return {"version": 1, "host": "smtp.example.net", "port": 465, "security": "ssl",
            "username": "wally", "password": "secret", "sender": "sprinkler@example.net"}


class ConfigTests(unittest.TestCase):
    def test_smtp_round_trip_validation_and_permissions(self):
        config = decode_smtp(valid_smtp())
        self.assertEqual(config.host, "smtp.example.net")
        for change in (
            {"version": 2}, {"host": " "}, {"port": 0}, {"port": "465"},
            {"security": "tls"}, {"username": 5}, {"username": "wally", "password": ""},
            {"sender": "not-an-email"},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                decode_smtp({**valid_smtp(), **change})
        with tempfile.TemporaryDirectory() as directory:
            path = smtp_path(Path(directory) / "settings.json")
            path.write_text(json.dumps(valid_smtp()), encoding="utf-8")
            os.chmod(path, 0o644)
            with self.assertRaises(ValueError):
                load_smtp(path)
            os.chmod(path, 0o600)
            self.assertEqual(load_smtp(path), config)

    def test_notify_round_trip_and_validation(self):
        config = decode_notify({"version": 1, "enabled": True,
                                "recipients": ["a@example.net", "b@example.net"]})
        self.assertEqual(config.recipients, ("a@example.net", "b@example.net"))
        self.assertEqual(decode_notify(encode_notify(config)), config)
        for data in (
            {"version": 2, "enabled": True, "recipients": []},
            {"version": 1, "enabled": "yes", "recipients": []},
            {"version": 1, "enabled": True, "recipients": ["bad"]},
            {"version": 1, "enabled": True, "recipients": ["a@example.net"] * 2},
            {"version": 1, "enabled": True, "recipients": [f"user{i}@example.net" for i in range(11)]},
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                decode_notify(data)
        with tempfile.TemporaryDirectory() as directory:
            path = notify_path(Path(directory) / "settings.json")
            path.write_text(json.dumps(encode_notify(config)), encoding="utf-8")
            self.assertEqual(load_notify(path), config)
        for invalid in (5, "no-at-sign", "a@b", "spaces in@example.net"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_recipient(invalid)


class NotifierTests(unittest.TestCase):
    def make_notifier(self, smtp=True, enabled=True, recipients=("a@example.net",), fail=False):
        sent = []

        def sender(config, to, subject, body):
            if fail:
                raise OSError("relay refused")
            sent.append((to, subject, body))

        notifier = Notifier(
            decode_smtp(valid_smtp()) if smtp else None,
            NotifyConfig(enabled, tuple(recipients)),
            sender=sender, batch_seconds=0, cooldown_seconds=0,
        )
        return notifier, sent

    def wait(self, notifier):
        if notifier.worker is not None:
            notifier.worker.join(5)

    def test_alert_events_are_batched_into_one_email(self):
        notifier, sent = self.make_notifier()
        notifier.observe(8, "Spa Pump", "STATION FAULT", "Drew 12 A")
        notifier.observe(None, "Controller", "GARDEN FAULT", "Board offline")
        notifier.observe(1, "Back Yard", "ON", "Routine")  # not an alert
        self.wait(notifier)
        self.assertEqual(len(sent), 1)
        to, subject, body = sent[0]
        self.assertEqual(to, ("a@example.net",))
        self.assertIn("fault", subject.lower())
        self.assertIn("Station 9 Spa Pump: STATION FAULT - Drew 12 A", body)
        self.assertIn("GARDEN FAULT - Board offline", body)
        self.assertNotIn("Routine", body)
        status = notifier.status()
        self.assertTrue(status["smtp_configured"])
        self.assertIsNotNone(status["last_sent"])
        self.assertEqual(status["last_error"], "")

    def test_no_email_without_smtp_recipients_or_when_disabled(self):
        for kwargs in ({"smtp": False}, {"recipients": ()}, {"enabled": False}):
            with self.subTest(kwargs=kwargs):
                notifier, sent = self.make_notifier(**kwargs)
                notifier.observe(None, "Controller", "FAULT", "Broken")
                self.wait(notifier)
                self.assertEqual(sent, [])

    def test_send_failures_are_recorded_and_never_raise(self):
        notifier, _ = self.make_notifier(fail=True)
        notifier.observe(None, "Controller", "FAULT", "Broken")
        self.wait(notifier)
        self.assertIn("relay refused", notifier.status()["last_error"])
        with self.assertRaises(ValueError):
            notifier.send_test()

    def test_send_test_requires_smtp_and_recipients(self):
        notifier, sent = self.make_notifier()
        notifier.send_test()
        self.assertEqual(len(sent), 1)
        self.assertIn("test", sent[0][1].lower())
        for kwargs in ({"smtp": False}, {"recipients": ()}):
            with self.subTest(kwargs=kwargs):
                notifier, _ = self.make_notifier(**kwargs)
                with self.assertRaises(ValueError):
                    notifier.send_test()

    def test_set_recipients_applies_live(self):
        notifier, sent = self.make_notifier()
        notifier.set_recipients(NotifyConfig(True, ("new@example.net",)))
        notifier.observe(None, "Controller", "FAULT", "Broken")
        self.wait(notifier)
        self.assertEqual(sent[0][0], ("new@example.net",))
        self.assertEqual(notifier.status()["recipients"], ["new@example.net"])


if __name__ == "__main__":
    unittest.main()
