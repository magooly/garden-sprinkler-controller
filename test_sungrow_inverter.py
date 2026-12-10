"""Sungrow Modbus decoding, gate hysteresis and monitor tests; no real inverter."""

import json
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path

from sungrow_inverter import (
    DATA_ADDRESS, DATA_COUNT, SERIAL_ADDRESS, SERIAL_COUNT,
    GateConfig, GenerationGate, InverterConfig, InverterMonitor, SungrowInverter,
    decode_config, encode_config, inverter_path, load_config,
)
from waveshare_relay import ModbusDeviceError, ModbusError


def valid_config() -> dict[str, object]:
    return {
        "version": 1, "host": "192.168.0.123", "port": 502, "unit_id": 1,
        "gates": [{"channel": 16, "off_below_watts": 100, "off_hold_minutes": 10,
                   "resume_above_watts": 300, "resume_hold_minutes": 5}],
    }


class ConfigTests(unittest.TestCase):
    def test_round_trip_and_optional_gates(self):
        config = decode_config(valid_config())
        self.assertEqual(config.host, "192.168.0.123")
        self.assertEqual(config.gates[0].channel, 16)
        self.assertEqual(decode_config(encode_config(config)), config)
        bare = decode_config({**valid_config(), "gates": []})
        self.assertEqual(bare.gates, ())
        two = decode_config({**valid_config(), "gates": [
            {"channel": 16, "off_below_watts": 100, "off_hold_minutes": 10,
             "resume_above_watts": 300, "resume_hold_minutes": 5},
            {"channel": 8, "off_below_watts": 50, "off_hold_minutes": 5,
             "resume_above_watts": 200, "resume_hold_minutes": 2},
        ]})
        self.assertEqual([gate.channel for gate in two.gates], [8, 16])
        with tempfile.TemporaryDirectory() as directory:
            path = inverter_path(Path(directory) / "settings.json")
            path.write_text(json.dumps(valid_config()), encoding="utf-8")
            self.assertEqual(load_config(path), config)

    def test_rejected_configurations(self):
        gate = dict(valid_config()["gates"][0])
        for change in (
            {"version": 2}, {"host": "8.8.8.8"}, {"host": "127.0.0.1"}, {"host": 5},
            {"port": 0}, {"port": "502"}, {"unit_id": 248}, {"unit_id": True},
            {"gates": {"channel": 16}}, {"gates": [7]}, {"gates": [{"channel": 16}]},
            {"gates": [gate, gate]},
            {"gates": [{**gate, "channel": 7}]},
            {"gates": [{**gate, "channel": 24}]},
            {"gates": [{**gate, "off_below_watts": 300}]},
            {"gates": [{**gate, "off_below_watts": -1}]},
            {"gates": [{**gate, "off_hold_minutes": 0}]},
            {"gates": [{**gate, "resume_hold_minutes": 1441}]},
            {"gates": [{**gate, "resume_above_watts": True}]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                decode_config({**valid_config(), **change})
        with self.assertRaises(ValueError):
            decode_config({**valid_config(), "extra": 1})


class GenerationGateTests(unittest.TestCase):
    def make_gate(self) -> GenerationGate:
        return GenerationGate(GateConfig(16, 100, 10, 300, 5))

    def test_first_reading_decides_immediately(self):
        self.assertTrue(self.make_gate().update(0, 0.0))
        self.assertTrue(self.make_gate().update(None, 0.0))
        self.assertTrue(self.make_gate().update(150, 0.0))
        self.assertFalse(self.make_gate().update(300, 0.0))

    def test_off_hold_requires_sustained_low_generation(self):
        gate = self.make_gate()
        self.assertFalse(gate.update(2000, 0))
        self.assertFalse(gate.update(50, 30))
        self.assertFalse(gate.update(50, 30 + 599))
        # A single recovery above the off threshold restarts the hold.
        self.assertFalse(gate.update(150, 660))
        self.assertFalse(gate.update(0, 700))
        self.assertFalse(gate.update(None, 1200))
        self.assertTrue(gate.update(0, 700 + 600))

    def test_resume_hold_requires_sustained_generation(self):
        gate = self.make_gate()
        self.assertTrue(gate.update(0, 0))
        self.assertTrue(gate.update(350, 10))
        self.assertTrue(gate.update(350, 10 + 299))
        self.assertTrue(gate.update(200, 400))  # between thresholds: no change
        self.assertTrue(gate.update(350, 500))
        self.assertFalse(gate.update(350, 500 + 300))
        self.assertFalse(gate.update(200, 900))  # between thresholds stays clear

    def test_invalid_readings_are_rejected(self):
        gate = self.make_gate()
        for invalid in (float("nan"), float("inf"), -1, True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                gate.update(invalid, 0.0)
        with self.assertRaises(ValueError):
            gate.update(100, float("nan"))


def modbus_reply(request: bytes, registers: dict[int, int], exception: int | None = None) -> bytes:
    transaction, protocol, _, unit, function, address, count = struct.unpack(">HHHBBHH", request)
    assert protocol == 0 and function == 0x04
    if exception is not None:
        return struct.pack(">HHHBBB", transaction, 0, 3, unit, function | 0x80, exception)
    words = [registers.get(address + offset, 0) for offset in range(count)]
    body = struct.pack(f">{count}H", *words)
    return struct.pack(">HHHBBB", transaction, 0, 3 + len(body), unit, function, len(body)) + body


class FakeInverterServer:
    def __init__(self, registers: dict[int, int], exception: int | None = None) -> None:
        self.registers, self.exception = registers, exception
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        while True:
            try:
                connection, _ = self.listener.accept()
            except OSError:
                return
            with connection:
                request = connection.recv(12)
                if len(request) == 12:
                    connection.sendall(modbus_reply(request, self.registers, self.exception))

    def close(self) -> None:
        self.listener.close()
        self.thread.join(2)


def sample_registers() -> dict[int, int]:
    registers = {SERIAL_ADDRESS + index: word for index, word in enumerate(
        struct.unpack(">10H", b"A2141701913".ljust(20, b"\x00")),
    )}
    registers.update({
        DATA_ADDRESS + 0: 0x2437,       # device type
        DATA_ADDRESS + 1: 100,          # nominal power 10.0 kW
        DATA_ADDRESS + 3: 123,          # daily yield 12.3 kWh
        DATA_ADDRESS + 4: 50000,        # total yield low word
        DATA_ADDRESS + 5: 1,            # total yield high word
        DATA_ADDRESS + 8: 355,          # temperature 35.5 C
        DATA_ADDRESS + 11: 3101,        # MPPT1 310.1 V
        DATA_ADDRESS + 12: 41,          # MPPT1 4.1 A
        DATA_ADDRESS + 13: 2985,        # MPPT2 298.5 V
        DATA_ADDRESS + 14: 38,          # MPPT2 3.8 A
        DATA_ADDRESS + 17: 2600,        # DC power low word
        DATA_ADDRESS + 19: 2405,        # grid 240.5 V
        DATA_ADDRESS + 31: 2500,        # active power low word
        DATA_ADDRESS + 36: 500,         # 50.0 Hz
        DATA_ADDRESS + 38: 0x0000,      # running
    })
    return registers


class SungrowInverterTests(unittest.TestCase):
    def test_read_status_decodes_all_fields(self):
        server = FakeInverterServer(sample_registers())
        self.addCleanup(server.close)
        reading = SungrowInverter("127.0.0.1", server.port, 1).read_status()
        self.assertEqual(reading["serial"], "A2141701913")
        self.assertEqual(reading["device_type"], 0x2437)
        self.assertEqual(reading["nominal_power_kw"], 10.0)
        self.assertEqual(reading["state"], "Running")
        self.assertEqual(reading["active_power_watts"], 2500)
        self.assertEqual(reading["dc_power_watts"], 2600)
        self.assertEqual(reading["daily_yield_kwh"], 12.3)
        self.assertEqual(reading["total_yield_kwh"], 50000 + 0x10000)
        self.assertEqual(reading["internal_temperature_c"], 35.5)
        self.assertEqual(reading["grid_voltage_v"], 240.5)
        self.assertEqual(reading["grid_frequency_hz"], 50.0)
        self.assertEqual(reading["mppt"], [
            {"voltage_v": 310.1, "current_a": 4.1},
            {"voltage_v": 298.5, "current_a": 3.8},
        ])

    def test_negative_temperature_and_unknown_state(self):
        registers = sample_registers()
        registers[DATA_ADDRESS + 8] = 0x10000 - 25  # -2.5 C
        registers[DATA_ADDRESS + 38] = 0x4242
        server = FakeInverterServer(registers)
        self.addCleanup(server.close)
        reading = SungrowInverter("127.0.0.1", server.port, 1).read_status()
        self.assertEqual(reading["internal_temperature_c"], -2.5)
        self.assertEqual(reading["state"], "Unknown state 0x4242")

    def test_device_exception_and_connection_failures(self):
        server = FakeInverterServer(sample_registers(), exception=0x02)
        self.addCleanup(server.close)
        with self.assertRaises(ModbusDeviceError):
            SungrowInverter("127.0.0.1", server.port, 1).read_status()
        unused = socket.create_server(("127.0.0.1", 0))
        port = unused.getsockname()[1]
        unused.close()
        with self.assertRaises(ModbusError):
            SungrowInverter("127.0.0.1", port, 1, timeout=0.5).read_status()

    def test_rejected_construction(self):
        for kwargs in (
            {"host": " "}, {"port": 0}, {"port": "502"}, {"unit_id": 248}, {"timeout": 0},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                SungrowInverter(**{"host": "192.168.0.123", **kwargs})


class InverterMonitorTests(unittest.TestCase):
    def make_monitor(self, readings: list[object], clock: list[float]) -> InverterMonitor:
        sequence = iter(readings)

        def reader() -> dict[str, object]:
            value = next(sequence)
            if isinstance(value, Exception):
                raise value
            return {"active_power_watts": value, "state": "Running"}

        config = decode_config(valid_config())
        return InverterMonitor(config, reader=reader, clock=lambda: clock[0])

    def test_poll_updates_reading_gates_and_errors(self):
        clock = [0.0]
        monitor = self.make_monitor([2000, OSError("inverter offline"), 2000], clock)
        self.assertEqual(monitor.gate_states(), {})
        monitor.poll_now()
        self.assertEqual(monitor.gate_states(), {16: False})
        status = monitor.status()
        self.assertTrue(status["configured"])
        # "error" is reserved by the control-socket reply protocol.
        self.assertNotIn("error", status)
        self.assertEqual(status["reading"]["active_power_watts"], 2000)
        self.assertEqual(status["read_error"], "")
        self.assertEqual(status["gates"][0]["active"], False)
        self.assertEqual(status["gates"][0]["channel"], 16)
        clock[0] = 100.0
        monitor.poll_now()
        status = monitor.status()
        self.assertEqual(status["read_error"], "inverter offline")
        # The last good reading is kept for display while unavailable.
        self.assertEqual(status["reading"]["active_power_watts"], 2000)
        self.assertEqual(monitor.gate_states(), {16: False})
        clock[0] = 100.0 + 601
        monitor.poll_now()
        self.assertEqual(monitor.status()["read_error"], "")

    def test_unknown_generation_activates_the_gate_after_the_hold(self):
        clock = [0.0]
        monitor = self.make_monitor([2000] + [OSError("offline")] * 3, clock)
        monitor.poll_now()
        self.assertEqual(monitor.gate_states(), {16: False})
        clock[0] = 31.0
        monitor.poll_now()
        self.assertEqual(monitor.gate_states(), {16: False})
        clock[0] = 31.0 + 600
        monitor.poll_now()
        self.assertEqual(monitor.gate_states(), {16: True})

    def test_gateless_monitor_reports_no_gates(self):
        config = decode_config({**valid_config(), "gates": []})
        monitor = InverterMonitor(config, reader=lambda: {"active_power_watts": 500})
        monitor.poll_now()
        self.assertEqual(monitor.gate_states(), {})
        self.assertEqual(monitor.status()["gates"], [])

    def test_apply_gate_adds_retunes_and_removes_stations_live(self):
        clock = [0.0]
        monitor = self.make_monitor([2000, 0], clock)
        monitor.poll_now()
        # A station added live is decided immediately by the last reading.
        updated = monitor.apply_gate(GateConfig(8, 50, 5, 200, 2))
        self.assertEqual([gate.channel for gate in updated.gates], [8, 16])
        self.assertEqual(monitor.gate_states(), {8: False, 16: False})
        # Retuning keeps the hold state and timers; only thresholds change.
        monitor.apply_gate(GateConfig(16, 150, 15, 400, 8))
        self.assertEqual(monitor.gate_states(), {16: False, 8: False})
        status = {gate["channel"]: gate for gate in monitor.status()["gates"]}
        self.assertEqual(status[16]["off_below_watts"], 150)
        self.assertEqual(status[8]["resume_above_watts"], 200)
        clock[0] = 31.0
        monitor.poll_now()  # 0 W: candidates start, no flip before the holds
        self.assertEqual(monitor.gate_states(), {8: False, 16: False})
        removed = monitor.remove_gate(8)
        self.assertEqual([gate.channel for gate in removed.gates], [16])
        self.assertEqual(monitor.gate_states(), {16: False})
        with self.assertRaises(ValueError):
            monitor.remove_gate(8)

    def test_poll_due_rate_limits_background_polls(self):
        clock = [0.0]
        monitor = self.make_monitor([2000, 2000], clock)
        monitor.poll_due()
        monitor.worker.join(2)
        self.assertEqual(monitor.gate_states(), {16: False})
        monitor.poll_due()  # within POLL_SECONDS: no new worker
        self.assertFalse(monitor.worker.is_alive())
        clock[0] = 31.0
        monitor.poll_due()
        monitor.worker.join(2)
        self.assertEqual(monitor.status()["reading"]["active_power_watts"], 2000)


if __name__ == "__main__":
    unittest.main()
