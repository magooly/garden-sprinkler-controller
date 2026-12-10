"""Authentication, loopback binding, and command routing for phone control."""

from http.cookies import SimpleCookie
from http.client import HTTPConnection
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from controller import default_zones, encode_zones
from phone_server import LOGIN_FAILURE_LIMIT, LOGIN_FAILURE_WINDOW, create_server, load_password

PASSWORD = "a-private-phone-password-long-enough"


def service_status() -> dict[str, object]:
    return {
        "protocol": 2,
        "continuous_supported": True,
        "manual_timers_supported": True,
        "continuous_reminders_supported": True,
        "full_backup_supported": True,
        "settings": encode_zones(default_zones()),
        "channel_count": 8,
        "master_channel": 7,
        "runs": [],
        "rain_paused": False,
        "pump_on": False,
        "fault": "",
        "revision": "revision-1",
    }


class PhoneServerTests(unittest.TestCase):
    def test_inverter_endpoint_requires_auth_and_forwards_the_service_reply(self):
        self.assertEqual(self.request("GET", "/api/inverter")[0], 401)
        cookie, _ = self.login()
        payload = {"configured": True, "host": "192.168.0.123", "port": 502, "unit_id": 1,
                   "reading": {"active_power_watts": 2500}, "read_error": "", "updated": None,
                   "gates": [{"channel": 16, "active": False}], "eligible_channels": [8, 16]}
        self.mock_exchange.return_value = payload
        code, result, _ = self.request("GET", "/api/inverter", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(result["inverter"], payload)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "inverter_status"})

    def test_notifications_endpoints_validate_and_forward(self):
        self.assertEqual(self.request("GET", "/api/notifications")[0], 401)
        cookie, csrf = self.login()
        payload = {"smtp_configured": False, "sender": "", "enabled": True,
                   "recipients": [], "last_sent": None, "last_error": "", "alert_events": []}
        self.mock_exchange.return_value = payload
        code, result, _ = self.request("GET", "/api/notifications", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(result["notifications"], payload)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "notify_status"})
        body = {"enabled": True, "recipients": ["a@example.net"],
                "expected": {"enabled": True, "recipients": []}}
        self.assertEqual(self.request("POST", "/api/notifications", body, cookie)[0], 403)
        for invalid in (
            {**body, "enabled": "yes"},
            {**body, "recipients": "a@example.net"},
            {**body, "recipients": ["bad-address"]},
            {**body, "recipients": [f"user{i}@example.net" for i in range(11)]},
            {**body, "expected": {"enabled": True}},
            {key: value for key, value in body.items() if key != "expected"},
        ):
            self.assertEqual(self.request("POST", "/api/notifications", invalid, cookie, csrf)[0], 400)
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/notifications", body, cookie, csrf)[0], 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "notify_recipients", **body})
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/notify-test", {"extra": 1}, cookie, csrf)[0], 400)
        self.assertEqual(self.request("POST", "/api/notify-test", {}, cookie, csrf)[0], 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "notify_test"})

    def test_solar_gate_endpoint_validates_and_forwards(self):
        thresholds = {"off_below_watts": 100, "off_hold_minutes": 10,
                      "resume_above_watts": 300, "resume_hold_minutes": 5}
        body = {"action": "set", "channel": 16, "expected": None, **thresholds}
        self.assertEqual(self.request("POST", "/api/solar-gate", body)[0], 401)
        cookie, csrf = self.login()
        self.assertEqual(self.request("POST", "/api/solar-gate", body, cookie)[0], 403)
        for invalid in (
            {**body, "channel": 7},
            {**body, "off_below_watts": "100"},
            {**body, "action": "toggle"},
            {**body, "expected": {"off_below_watts": 100}},
            {"action": "remove", "channel": 16, "expected": None, **thresholds},
            {k: v for k, v in body.items() if k != "off_hold_minutes"},
        ):
            self.assertEqual(self.request("POST", "/api/solar-gate", invalid, cookie, csrf)[0], 400)
        self.mock_exchange.return_value = {"configured": True, "gates": []}
        code, result, _ = self.request("POST", "/api/solar-gate", body, cookie, csrf)
        self.assertEqual(code, 200)
        self.assertEqual(result["inverter"], {"configured": True, "gates": []})
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "solar_gate", **body})
        self.mock_exchange.reset_mock()
        remove = {"action": "remove", "channel": 16, "expected": thresholds}
        code, _, _ = self.request("POST", "/api/solar-gate", remove, cookie, csrf)
        self.assertEqual(code, 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "solar_gate", **remove})

    def test_current_limit_requires_auth_tapo_plug_and_valid_amps(self):
        from controller import decode_zones
        body = {"channel": 8, "amps": 9.5, "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/current-limit", body)[0], 401)
        cookie, csrf = self.login()
        current = service_status()
        current.update({"settings": encode_zones(default_zones(16)), "channel_count": 16,
                        "tapo": [{"channel": 8, "assigned": True, "off_peak": False},
                                 {"channel": 9, "assigned": False}]})
        self.mock_exchange.return_value = current
        self.assertEqual(self.request("POST", "/api/current-limit", body, cookie)[0], 403)
        for invalid in ({"channel": 9}, {"channel": 2}, {"amps": 0}, {"amps": 16.5},
                        {"amps": "9"}, {"amps": True}, {"revision": "stale"}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.request("POST", "/api/current-limit",
                                              {**body, **invalid}, cookie, csrf)[0], 400)
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/current-limit", body, cookie, csrf)[0], 200)
        saved = decode_zones(self.mock_exchange.call_args.args[1]["settings"])
        self.assertEqual(saved[8].max_current_amps, 9.5)
        current["settings"] = encode_zones(saved)
        self.assertEqual(self.request("POST", "/api/current-limit",
                                      {**body, "amps": None}, cookie, csrf)[0], 200)
        saved = decode_zones(self.mock_exchange.call_args.args[1]["settings"])
        self.assertIsNone(saved[8].max_current_amps)
        code, status_result, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertIn("max_current_amps", status_result["status"]["channels"][8])

    def test_status_reports_solar_holds_and_rejects_invalid_hold_lists(self):
        cookie, _ = self.login()
        data = service_status()
        data.update({"settings": encode_zones(default_zones(16)), "channel_count": 16,
                     "inhibited": {"8": "Solar hold: the inverter is not generating."}})
        self.mock_exchange.return_value = data
        code, result, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(code, 200)
        channels = result["status"]["channels"]
        self.assertEqual(channels[8]["solar_hold"], "Solar hold: the inverter is not generating.")
        self.assertEqual(channels[9]["solar_hold"], "")
        self.mock_exchange.return_value = {**data, "inhibited": {"8": 5}}
        self.assertEqual(self.request("GET", "/api/status", cookie=cookie)[0], 503)

    def test_phone_controls_and_status_support_station_24(self):
        cookie, csrf = self.login()
        data = service_status()
        data.update({"settings": encode_zones(default_zones(24)), "channel_count": 24,
                     "available_channels": list(range(8)) + [23]})
        self.mock_exchange.return_value = data
        code, result, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertEqual(len(result["status"]["channels"]), 24)
        self.assertTrue(result["status"]["channels"][23]["available"])
        self.mock_exchange.reset_mock()
        code, _, _ = self.request("POST", "/api/command",
                                  {"action": "stop", "channel": 23}, cookie, csrf)
        self.assertEqual(code, 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "stop", "channel": 23})

    def test_random_routine_requires_auth_revision_and_eligible_plug(self):
        from controller import decode_zones
        body = {"channel": 8, "enabled": True, "start": "18:00", "stop": "04:00",
                "minimum_minutes": 3, "maximum_minutes": 15, "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/random-routine", body)[0], 401)
        cookie, csrf = self.login()
        current = service_status()
        current.update({"settings": encode_zones(default_zones(16)), "channel_count": 16,
                        "random_routine_supported": True,
                        "tapo": [{"channel": 8, "assigned": True, "off_peak": False},
                                 {"channel": 15, "assigned": True, "off_peak": True}]})
        self.mock_exchange.return_value = current
        self.assertEqual(self.request("POST", "/api/random-routine", body, cookie)[0], 403)
        for invalid in ({"channel": 15}, {"channel": 9}, {"enabled": "true"},
                        {"start": "04:00"}, {"minimum_minutes": 16}, {"revision": "stale"}):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.request("POST", "/api/random-routine",
                                              {**body, **invalid}, cookie, csrf)[0], 400)
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/random-routine", body, cookie, csrf)[0], 200)
        request = self.mock_exchange.call_args.args[1]
        saved = decode_zones(request["settings"])
        self.assertTrue(saved[8].random_routine.enabled)
        self.assertEqual(saved[8].random_routine.start, "18:00")
        self.assertEqual(saved[:8], default_zones(16)[:8])
        current["settings"] = encode_zones(saved)
        current["tapo"] = [{"channel": 8, "assigned": False}]
        self.assertEqual(self.request("POST", "/api/random-routine",
                                      {**body, "enabled": False}, cookie, csrf)[0], 200)
        saved = decode_zones(self.mock_exchange.call_args.args[1]["settings"])
        self.assertFalse(saved[8].random_routine.enabled)

    def test_electricity_rate_requires_auth_csrf_valid_rate_and_expected_value(self):
        body = {"channel": 15, "rate": "30.125", "expected_rate": None}
        self.assertEqual(self.request("POST", "/api/tapo-rate", body)[0], 401)
        cookie, csrf = self.login()
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/tapo-rate", body, cookie)[0], 403)
        for invalid in ({"channel": True}, {"channel": 7}, {"rate": "-1"},
                        {"rate": "NaN"}, {"rate": 30}, {"rate": "1.12345"},
                        {"expected_rate": 30}, {"expected_rate": "30.0"}, {"extra": 1}):
            self.assertEqual(self.request("POST", "/api/tapo-rate", {**body, **invalid}, cookie, csrf)[0], 400)
        missing = {key: value for key, value in body.items() if key != "expected_rate"}
        self.assertEqual(self.request("POST", "/api/tapo-rate", missing, cookie, csrf)[0], 400)
        self.mock_exchange.assert_not_called()
        self.mock_exchange.return_value = {"rate_cents_per_kwh": "30.125"}
        code, result, _ = self.request("POST", "/api/tapo-rate", body, cookie, csrf)
        self.assertEqual(code, 200)
        self.assertEqual(result["rate_cents_per_kwh"], "30.125")
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "tapo_rate", **body})
        self.mock_exchange.side_effect = OSError("Rate storage unavailable")
        self.assertEqual(self.request("POST", "/api/tapo-rate", body, cookie, csrf)[0], 503)

    def test_saved_24_7_mode_requires_auth_csrf_revision_and_appliance_channel(self):
        body = {"channel": 15, "enabled": True, "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/continuous-schedule", body)[0], 401)
        cookie, csrf = self.login()
        current = service_status()
        current.update({
            "settings": encode_zones(default_zones(16)), "channel_count": 16,
            "continuous_schedule_supported": True,
        })
        self.mock_exchange.return_value = current
        self.assertEqual(self.request("POST", "/api/continuous-schedule", body, cookie)[0], 403)
        for invalid in ({"channel": 0}, {"enabled": "true"}, {"revision": "stale"}):
            self.assertEqual(self.request("POST", "/api/continuous-schedule", {**body, **invalid}, cookie, csrf)[0], 400)
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/continuous-schedule", body, cookie, csrf)[0], 200)
        from controller import decode_zones
        saved = decode_zones(self.mock_exchange.call_args.args[1]["settings"])
        self.assertTrue(saved[15].continuous_schedule)
        self.assertTrue(saved[15].enabled)
        self.assertEqual(saved[:15], default_zones(16)[:15])

    def test_phone_accepts_routine_without_deadline_only_for_saved_24_7_mode(self):
        from dataclasses import replace
        zones = default_zones(16)
        zones[15] = replace(zones[15], enabled=True, continuous_schedule=True)
        current = service_status()
        current.update({
            "settings": encode_zones(zones), "channel_count": 16,
            "runs": [{"channel": 15, "source": "Routine", "remaining": None}],
        })
        self.mock_exchange.return_value = current
        cookie, _ = self.login()
        code, result, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(code, 200)
        self.assertTrue(result["status"]["channels"][15]["continuous_schedule"])
        current["runs"][0]["channel"] = 0
        self.assertEqual(self.request("GET", "/api/status", cookie=cookie)[0], 503)

    def test_group_stops_and_station_retry_require_auth_csrf_and_preserve_local_faults(self):
        for action in ("stop_garden", "stop_appliances", "retry_station"):
            body = {"action": action, "channel": 8}
            self.assertEqual(self.request("POST", "/api/command", body)[0], 401)
        cookie, csrf = self.login()
        data = service_status()
        data.update({
            "settings": encode_zones(default_zones(16)), "channel_count": 16,
            "group_controls_supported": True, "garden_fault": "",
            "channel_faults": {"8": "plug unavailable"},
        })
        self.mock_exchange.return_value = data
        for action in ("stop_garden", "stop_appliances", "retry_station"):
            self.mock_exchange.reset_mock()
            body = {"action": action, "channel": 8}
            self.assertEqual(self.request("POST", "/api/command", body, cookie)[0], 403)
            self.mock_exchange.assert_not_called()
            status, response, _ = self.request("POST", "/api/command", body, cookie, csrf)
            self.assertEqual(status, 200)
            self.assertFalse(response["status"]["fault"])
            self.assertFalse(response["status"]["channels"][0]["fault"])
            self.assertEqual(response["status"]["channels"][8]["fault"], "plug unavailable")
            expected = {"command": action}
            if action == "retry_station":
                expected["channel"] = 8
            self.mock_exchange.assert_called_once_with(self.socket_path, expected)

    def test_tapo_timeline_auth_and_channel_validation(self) -> None:
        self.assertEqual(self.request("GET", "/api/tapo-timeline?channel=8")[0], 401)
        cookie, _ = self.login()
        self.mock_exchange.return_value = {"channel": 8, "segments": [], "events": []}
        status, data, _ = self.request("GET", "/api/tapo-timeline?channel=8", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(data["timeline"]["channel"], 8)
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "tapo_timeline", "channel": 8, "hours": 24},
        )
        self.mock_exchange.reset_mock()
        for query in ("channel=7", "channel=24", "channel=8&channel=9", "channel=bad", "channel=8&extra=1", "channel=8&hours=7", "channel=8&hours=6&hours=168"):
            self.assertEqual(self.request("GET", "/api/tapo-timeline?" + query, cookie=cookie)[0], 503)
        self.mock_exchange.assert_not_called()
        for hours in (6, 24, 168):
            self.mock_exchange.reset_mock()
            self.assertEqual(self.request("GET", f"/api/tapo-timeline?channel=8&hours={hours}", cookie=cookie)[0], 200)
            self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "tapo_timeline", "channel": 8, "hours": hours})

    def test_health_is_authenticated_read_only_and_reports_phone_service(self):
        self.assertEqual(self.request("GET", "/api/system-health")[0], 401)
        cookie, _ = self.login()
        self.mock_exchange.return_value = {"checks": [], "checked_at": "2026-11-15T00:00:00Z"}
        status, data, _ = self.request("GET", "/api/system-health", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(data["health"]["checks"][0]["label"], "Phone service")
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "system_health"})

    def test_tapo_details_require_auth_and_only_route_read_command(self) -> None:
        self.assertEqual(self.request("GET", "/api/tapo-details")[0], 401)
        cookie, _ = self.login()
        self.mock_exchange.return_value = {"reading": False, "rows": []}
        status, body, _ = self.request("GET", "/api/tapo-details?refresh=1", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(body["details"]["rows"], [])
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "tapo_details", "refresh": True},
        )
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("GET", "/api/tapo-details?refresh=invalid", cookie=cookie)[0], 503)
        self.mock_exchange.assert_not_called()

    def test_window_pause_is_revision_guarded_and_changes_only_selected_group(self) -> None:
        cookie, csrf = self.login()
        current = service_status()
        self.mock_exchange.return_value = current
        body = {"channel": 1, "group": 2, "paused": True, "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/window-pause", body, cookie)[0], 403)
        self.mock_exchange.assert_not_called()
        for changes in ({"group": -1}, {"group": 4}, {"group": True}, {"paused": 1},
                        {"channel": 7}, {"channel": 15}, {"revision": "stale"}):
            self.assertEqual(self.request(
                "POST", "/api/window-pause", {**body, **changes}, cookie, csrf,
            )[0], 400)
        self.mock_exchange.reset_mock()
        status, response, _ = self.request("POST", "/api/window-pause", body, cookie, csrf)
        self.assertEqual(status, 200)
        self.assertEqual(self.mock_exchange.call_count, 2)
        save = self.mock_exchange.call_args.args[1]
        from controller import decode_zones
        from dataclasses import replace
        expected = default_zones()
        expected[1] = replace(expected[1], paused_windows=(False, False, True, False))
        self.assertEqual(decode_zones(save["settings"]), expected)
        self.assertEqual(save["revision"], "revision-1")
        self.assertIn("paused_windows", response["status"]["channels"][1])

    def test_rain_pause_requires_csrf_and_boolean(self) -> None:
        cookie, csrf = self.login()
        self.mock_exchange.return_value = service_status()
        body = {"action": "rain_pause", "paused": True}
        self.assertEqual(self.request("POST", "/api/command", body, cookie)[0], 403)
        self.mock_exchange.assert_not_called()
        for invalid in (None, 1, "true"):
            status, _, _ = self.request(
                "POST", "/api/command", {**body, "paused": invalid}, cookie, csrf,
            )
            self.assertEqual(status, 400)
        self.mock_exchange.assert_not_called()
        for paused in (True, False):
            status, _, _ = self.request(
                "POST", "/api/command", {**body, "paused": paused}, cookie, csrf,
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                self.mock_exchange.call_args.args[1],
                {"command": "rain_pause", "paused": paused},
            )

    def test_reminder_change_is_revision_guarded_and_validated(self) -> None:
        cookie, csrf = self.login()
        current = service_status()
        self.mock_exchange.return_value = current
        body = {"channel": 1, "minutes": 30, "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/reminder", body, cookie)[0], 403)
        status, _, _ = self.request("POST", "/api/reminder", body, cookie, csrf)
        self.assertEqual(status, 200)
        self.assertEqual(self.mock_exchange.call_count, 2)
        save = self.mock_exchange.call_args.args[1]
        self.assertEqual(save["revision"], "revision-1")
        self.assertEqual(save["settings"]["zones"][1]["continuous_reminder_minutes"], 30)
        self.mock_exchange.reset_mock()
        status, _, _ = self.request("POST", "/api/reminder", {**body, "minutes": 0}, cookie, csrf)
        self.assertEqual(status, 400)
        self.mock_exchange.assert_not_called()
        status, _, _ = self.request("POST", "/api/reminder", {**body, "revision": "stale"}, cookie, csrf)
        self.assertEqual(status, 400)
        self.assertEqual(self.mock_exchange.call_count, 1)

    def test_backup_restore_requires_auth_csrf_and_revision(self) -> None:
        self.assertEqual(self.request("GET", "/api/backup")[0], 401)
        cookie, csrf = self.login()
        self.mock_exchange.return_value = service_status()
        status, backup, _ = self.request("GET", "/api/backup", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertNotIn("settings", backup)
        self.assertEqual(backup["revision"], "revision-1")
        self.mock_exchange.reset_mock()
        archive = {"format": "test-encrypted-archive"}
        payload = {"archive": archive, "password": "four unrelated backup words", "revision": "revision-1"}
        self.assertEqual(self.request("POST", "/api/restore", payload, cookie)[0], 403)
        self.mock_exchange.assert_not_called()
        status, _, _ = self.request("POST", "/api/restore", payload, cookie, csrf)
        self.assertEqual(status, 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {
            "command": "backup_restore", **payload,
        })
        self.mock_exchange.reset_mock()
        status, _, _ = self.request("POST", "/api/restore", {
            "archive": archive, "revision": "revision-1",
        }, cookie, csrf)
        self.assertEqual(status, 400)
        self.mock_exchange.assert_not_called()

    def test_full_backup_export_and_preview_require_csrf_and_do_not_return_plaintext_settings(self) -> None:
        cookie, csrf = self.login()
        payload = {"password": "four unrelated backup words"}
        self.mock_exchange.return_value = {"archive": {"data": "encrypted"}, "summary": "All settings", "revision": "r"}
        self.mock_exchange.reset_mock()
        self.assertEqual(self.request("POST", "/api/backup", payload, cookie)[0], 403)
        self.mock_exchange.assert_not_called()
        status, response, _ = self.request("POST", "/api/backup", payload, cookie, csrf)
        self.assertEqual(status, 200)
        self.assertNotIn("settings", response)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "backup_export", **payload})
        self.mock_exchange.reset_mock()
        preview = {**payload, "archive": {"data": "encrypted"}}
        self.assertEqual(self.request("POST", "/api/backup-preview", preview, cookie, csrf)[0], 200)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "backup_preview", **preview})

    def test_activity_requires_sign_in_and_passes_offset(self) -> None:
        status, _, _ = self.request("GET", "/api/history?offset=25")
        self.assertEqual(status, 401)
        cookie, _ = self.login()
        self.mock_exchange.return_value = {
            "events": [], "offset": 25, "total": 25, "page_size": 25, "warning": "",
        }
        status, data, _ = self.request("GET", "/api/history?offset=25", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(data["history"]["offset"], 25)
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "history", "offset": 25},
        )
        self.mock_exchange.reset_mock()
        status, _, _ = self.request("GET", "/api/history?offset=bad", cookie=cookie)
        self.assertEqual(status, 503)
        self.mock_exchange.assert_not_called()
        self.mock_exchange.return_value = {"events": [], "offset": 0, "total": 0, "page_size": 25, "warning": ""}
        status, _, _ = self.request("GET", "/api/history?offset=0&filter=faults", cookie=cookie)
        self.assertEqual(status, 200)
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "history", "offset": 0, "filter": "faults"},
        )

    def setUp(self) -> None:
        self.directory = self.enterContext(tempfile.TemporaryDirectory())
        self.socket_path = Path(self.directory) / "control.sock"
        self.server = create_server(
            "127.0.0.1", 0, self.socket_path, PASSWORD,
        )
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        self.addCleanup(self._close_server)
        self.exchange = patch("phone_server.exchange")
        self.mock_exchange = self.exchange.start()
        self.addCleanup(self.exchange.stop)

    def _close_server(self) -> None:
        self.connection.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)

    def request(
        self, method: str, path: str, body: object | None = None,
        cookie: str = "", csrf: str = "",
    ) -> tuple[int, dict[str, object], dict[str, str]]:
        headers = {}
        encoded = None
        if body is not None:
            encoded = json.dumps(body)
            headers["Content-Type"] = "application/json"
        if cookie:
            headers["Cookie"] = cookie
        if csrf:
            headers["X-CSRF-Token"] = csrf
        self.connection.request(method, path, body=encoded, headers=headers)
        response = self.connection.getresponse()
        data = json.loads(response.read())
        return response.status, data, dict(response.getheaders())

    def login(self) -> tuple[str, str]:
        status, data, headers = self.request(
            "POST", "/api/login", {"password": PASSWORD},
        )
        self.assertEqual(status, 200)
        cookie = SimpleCookie()
        cookie.load(headers["Set-Cookie"])
        session_cookie = cookie["garden_session"].OutputString()
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("Secure", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        return session_cookie, str(data["csrf"])

    def test_static_interface_is_available_without_exposing_control_data(self) -> None:
        self.connection.request("GET", "/")
        response = self.connection.getresponse()
        self.assertEqual(response.status, 200)
        self.assertIn("text/html", response.getheader("Content-Type"))
        page = response.read()
        self.assertIn(b"Sprinklers", page)
        self.assertIn(b'id="tapo-sample-graphs"', page)
        self.assertIn(b'id="tapo-yearly-energy"', page)
        self.assertNotIn(b'id="tapo-metric"', page)
        self.assertIn(b'id="tapo-recorded-details" class="hidden"', page)
        self.assertIn(b"Back to graphs", page)
        self.assertIn(b"every 5 minutes", page)
        self.assertNotIn(b'id="group-health"', page)
        self.assertIn(b'id="open-health"', page)
        self.mock_exchange.assert_not_called()

    def test_status_and_commands_require_login_and_csrf(self) -> None:
        status, _, _ = self.request("GET", "/api/status")
        self.assertEqual(status, 401)
        cookie, csrf = self.login()
        status, _, _ = self.request(
            "POST", "/api/command", {"action": "run", "channel": 0}, cookie,
        )
        self.assertEqual(status, 403)
        self.mock_exchange.assert_not_called()
        self.mock_exchange.return_value = service_status()
        status, data, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertEqual(data["status"]["channels"][0]["channel"], 0)
        self.assertEqual(data["status"]["channels"][7]["master"], True)
        self.assertIs(data["status"]["channels"][0]["pump_exempt"], False)
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "status"},
        )
        status, _, _ = self.request(
            "POST", "/api/command", {"action": "run", "channel": 0}, cookie, csrf,
        )
        self.assertEqual(status, 200)
        self.mock_exchange.assert_called_with(
            self.socket_path, {"command": "manual", "channel": 0},
        )

    def test_password_file_requires_private_permissions_and_minimum_length(self) -> None:
        path = Path(self.directory) / "phone-password"
        path.write_text(PASSWORD, encoding="utf-8")
        path.chmod(0o600)
        self.assertEqual(load_password(path), PASSWORD)
        path.chmod(0o640)
        with self.assertRaisesRegex(ValueError, "mode 0600"):
            load_password(path)
        path.chmod(0o600)
        path.write_text("1234", encoding="utf-8")
        self.assertEqual(load_password(path), "1234")
        path.write_text("123", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "at least 4"):
            load_password(path)

    def test_four_digit_pin_login(self) -> None:
        self.server.expected_password = "1234"
        status, _, _ = self.request("POST", "/api/login", {"password": "1234"})
        self.assertEqual(status, 200)
        self.mock_exchange.assert_not_called()

    def test_failed_login_limit_blocks_until_window_expires(self) -> None:
        with patch("phone_server.time.monotonic", return_value=1000) as clock:
            for _ in range(LOGIN_FAILURE_LIMIT):
                status, _, _ = self.request("POST", "/api/login", {"password": "wrong"})
                self.assertEqual(status, 401)
            status, _, _ = self.request("POST", "/api/login", {"password": PASSWORD})
            self.assertEqual(status, 429)
            clock.return_value = 1000 + LOGIN_FAILURE_WINDOW - 1
            status, _, _ = self.request("POST", "/api/login", {"password": PASSWORD})
            self.assertEqual(status, 429)
            clock.return_value = 1000 + LOGIN_FAILURE_WINDOW
            status, _, _ = self.request("POST", "/api/login", {"password": PASSWORD})
            self.assertEqual(status, 200)
        self.mock_exchange.assert_not_called()

    def test_server_refuses_non_loopback_bind_addresses(self) -> None:
        for host in ("0.0.0.0", "192.0.2.1", "localhost"):
            with self.subTest(host=host), self.assertRaisesRegex(ValueError, "127.0.0.1"):
                create_server(host, 8765, self.socket_path, PASSWORD)

    def test_unknown_actions_and_master_pump_are_rejected(self) -> None:
        cookie, csrf = self.login()
        status, _, _ = self.request(
            "POST", "/api/command", {"action": "test"}, cookie, csrf,
        )
        self.assertEqual(status, 400)
        self.mock_exchange.assert_not_called()
        self.mock_exchange.side_effect = ValueError(
            "The master pump is controlled automatically.",
        )
        status, data, _ = self.request(
            "POST", "/api/command", {"action": "run", "channel": 7}, cookie, csrf,
        )
        self.assertEqual(status, 409)
        self.assertIn("master pump", data["error"])
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "manual", "channel": 7},
        )

    def test_stop_and_stop_all_actions_are_forwarded(self) -> None:
        cookie, csrf = self.login()
        self.mock_exchange.return_value = service_status()
        for body, command in (
            ({"action": "stop", "channel": 0}, {"command": "stop", "channel": 0}),
            ({"action": "stop_all"}, {"command": "stop_all"}),
        ):
            with self.subTest(command=command):
                status, _, _ = self.request(
                    "POST", "/api/command", body, cookie, csrf,
                )
                self.assertEqual(status, 200)
                self.assertEqual(self.mock_exchange.call_args.args, (
                    self.socket_path, command,
                ))

    def test_duration_forwarded_and_older_service_rejected(self) -> None:
        cookie, csrf = self.login()
        self.mock_exchange.return_value = service_status()
        status, data, _ = self.request(
            "POST", "/api/command",
            {"action": "run", "channel": 0, "duration_minutes": 30}, cookie, csrf,
        )
        self.assertEqual(status, 200)
        self.assertIsNone(data["status"]["channels"][0]["max_manual_minutes"])
        self.mock_exchange.assert_called_with(
            self.socket_path, {"command": "manual", "channel": 0, "duration_minutes": 30},
        )
        self.mock_exchange.reset_mock()
        self.mock_exchange.return_value = {**service_status(), "manual_timers_supported": False}
        status, _, _ = self.request(
            "POST", "/api/command",
            {"action": "run", "channel": 0, "duration_minutes": 30}, cookie, csrf,
        )
        self.assertEqual(status, 409)
        self.mock_exchange.assert_called_once_with(self.socket_path, {"command": "status"})
        self.mock_exchange.reset_mock()
        for duration in (0, 1441, True, "30"):
            status, _, _ = self.request(
                "POST", "/api/command",
                {"action": "run", "channel": 0, "duration_minutes": duration}, cookie, csrf,
            )
            self.assertEqual(status, 400)
        self.mock_exchange.assert_not_called()

    def test_continuous_command_and_null_remaining_are_forwarded(self) -> None:
        cookie, csrf = self.login()
        self.mock_exchange.return_value = {
            **service_status(),
            "runs": [{"channel": 0, "source": "Continuous", "remaining": None}],
        }
        status, data, _ = self.request(
            "POST", "/api/command", {"action": "continuous", "channel": 0}, cookie, csrf,
        )
        self.assertEqual(status, 200)
        self.assertTrue(data["status"]["continuous_supported"])
        self.assertIsNone(data["status"]["channels"][0]["running"]["remaining"])
        self.mock_exchange.assert_called_once_with(
            self.socket_path, {"command": "continuous", "channel": 0},
        )
        status, _, _ = self.request(
            "POST", "/api/command", {"action": "continuous", "channel": 0}, cookie,
        )
        self.assertEqual(status, 403)
        self.assertEqual(self.mock_exchange.call_count, 1)

    def test_null_remaining_rejected_for_timed_run(self) -> None:
        cookie, _ = self.login()
        self.mock_exchange.return_value = {
            **service_status(),
            "runs": [{"channel": 0, "source": "Manual", "remaining": None}],
        }
        status, _, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(status, 503)

    def test_logout_invalidates_session(self) -> None:
        cookie, csrf = self.login()
        status, _, _ = self.request(
            "POST", "/api/logout", {}, cookie, csrf,
        )
        self.assertEqual(status, 200)
        status, _, _ = self.request("GET", "/api/status", cookie=cookie)
        self.assertEqual(status, 401)


if __name__ == "__main__":
    unittest.main()
