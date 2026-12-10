"""Sungrow inverter reader and solar generation gate; read-only toward the inverter."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import fcntl
import ipaddress
import json
import math
from pathlib import Path
import socket
import struct
import threading
import time
from typing import Callable

from controller import _save_json
from waveshare_relay import ModbusDeviceError, ModbusError

POLL_SECONDS = 30
OPERATION_SECONDS = 3
SERIAL_ADDRESS, SERIAL_COUNT = 4989, 10
DATA_ADDRESS, DATA_COUNT = 4999, 40
WORK_STATES = {
    0x0000: "Running",
    0x1200: "Initial standby",
    0x1300: "Key stop",
    0x1400: "Standby",
    0x1500: "Emergency stop",
    0x1600: "Starting",
    0x2500: "Communication fault",
    0x5500: "Fault",
    0x8000: "Stopped",
    0x8100: "Derating run",
    0x8200: "Dispatch run",
    0x9100: "Alarm run",
}


def inverter_path(config: Path) -> Path:
    return config.with_name(config.name + ".sungrow.json")


@dataclass(frozen=True)
class GateConfig:
    """Hysteresis thresholds for forcing one appliance station off without generation."""

    channel: int
    off_below_watts: int = 100
    off_hold_minutes: int = 10
    resume_above_watts: int = 300
    resume_hold_minutes: int = 5

    def __post_init__(self) -> None:
        values = (self.channel, self.off_below_watts, self.off_hold_minutes,
                  self.resume_above_watts, self.resume_hold_minutes)
        if any(type(value) is not int for value in values):
            raise ValueError("Solar gate settings must be whole numbers.")
        if self.channel not in range(8, 24):
            raise ValueError("The solar gate controls appliance stations 9 to 24 only.")
        if not 0 <= self.off_below_watts < self.resume_above_watts <= 100_000:
            raise ValueError("The resume threshold must be above the off threshold, up to 100000 watts.")
        if not (1 <= self.off_hold_minutes <= 1440 and 1 <= self.resume_hold_minutes <= 1440):
            raise ValueError("Hold times must be 1 to 1440 minutes.")


@dataclass(frozen=True)
class InverterConfig:
    host: str
    port: int = 502
    unit_id: int = 1
    gates: tuple[GateConfig, ...] = ()


GATE_KEYS = ("off_below_watts", "off_hold_minutes", "resume_above_watts", "resume_hold_minutes")


def decode_config(data: object) -> InverterConfig:
    if (
        not isinstance(data, dict) or set(data) != {"version", "host", "port", "unit_id", "gates"}
        or type(data["version"]) is not int or data["version"] != 1
    ):
        raise ValueError("Sungrow settings must contain version 1 with host, port, unit_id and gates.")
    host, port, unit_id, gates = data["host"], data["port"], data["unit_id"], data["gates"]
    if not isinstance(host, str):
        raise ValueError("The inverter host must be a string.")
    address = ipaddress.IPv4Address(host)
    if not address.is_private or address.is_loopback or address.is_unspecified or address.is_link_local:
        raise ValueError("Use the inverter's private LAN IPv4 address.")
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("The inverter TCP port must be between 1 and 65535.")
    if type(unit_id) is not int or not 0 <= unit_id <= 247:
        raise ValueError("The Modbus unit ID must be between 0 and 247.")
    if not isinstance(gates, list):
        raise ValueError("Solar gates must be a list of station settings.")
    decoded = []
    for gate in gates:
        if not isinstance(gate, dict) or set(gate) != {"channel", *GATE_KEYS}:
            raise ValueError("Each solar gate needs channel, thresholds and hold times.")
        decoded.append(GateConfig(**gate))
    if len({gate.channel for gate in decoded}) != len(decoded):
        raise ValueError("Each station can only have one solar gate.")
    return InverterConfig(str(address), port, unit_id, tuple(sorted(decoded, key=lambda gate: gate.channel)))


def load_config(path: Path) -> InverterConfig:
    return decode_config(json.loads(path.read_text(encoding="utf-8")))


def encode_gate(gate: GateConfig) -> dict[str, int]:
    return {"channel": gate.channel, **{key: getattr(gate, key) for key in GATE_KEYS}}


def encode_config(config: InverterConfig) -> dict[str, object]:
    return {
        "version": 1, "host": config.host, "port": config.port, "unit_id": config.unit_id,
        "gates": [encode_gate(gate) for gate in config.gates],
    }


class SungrowInverter:
    """Synchronous, bounded Modbus TCP input-register reads; never writes to the inverter."""

    def __init__(self, host: str, port: int = 502, unit_id: int = 1, timeout: float = OPERATION_SECONDS) -> None:
        if not host.strip():
            raise ValueError("An inverter host is required.")
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("TCP port must be between 1 and 65535.")
        if type(unit_id) is not int or not 0 <= unit_id <= 247:
            raise ValueError("Modbus unit ID must be between 0 and 247.")
        if not math.isfinite(timeout) or not 0 < timeout <= 10:
            raise ValueError("Timeout must be greater than 0 and at most 10 seconds.")
        self.host, self.port, self.unit_id, self.timeout = host, port, unit_id, timeout
        self._transaction = 0

    def _read_input_registers(self, address: int, count: int) -> tuple[int, ...]:
        """Function 04 wrapped in Modbus TCP (MBAP) framing. This request cannot write."""
        self._transaction = (self._transaction + 1) % 0x10000
        request = struct.pack(
            ">HHHBBHH", self._transaction, 0, 6, self.unit_id, 0x04, address, count,
        )
        deadline = time.monotonic() + self.timeout
        try:
            with socket.create_connection((self.host, self.port), self.timeout) as sock:
                def receive(size: int) -> bytes:
                    result = bytearray()
                    while len(result) < size:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0:
                            raise TimeoutError("Modbus transaction deadline exceeded.")
                        sock.settimeout(remaining)
                        chunk = sock.recv(size - len(result))
                        if not chunk:
                            raise ModbusError("Connection closed before a full response.")
                        result.extend(chunk)
                    return bytes(result)

                sock.sendall(request)
                header = receive(8)
                transaction, protocol, length, unit, function = struct.unpack(">HHHBB", header)
                if transaction != self._transaction or protocol != 0 or unit != self.unit_id:
                    raise ModbusError("Response does not match the request.")
                if function not in (0x04, 0x84) or not 3 <= length <= 2 + 1 + 2 * count:
                    raise ModbusError(f"Unexpected Modbus function {function:02x} or length.")
                body = receive(length - 2)
        except OSError as exc:
            raise ModbusError(f"{self.host}:{self.port}, unit {self.unit_id}: {exc}") from exc
        if function & 0x80:
            raise ModbusDeviceError(
                f"Unit {self.unit_id} rejected the register read: exception code {body[0]:02x}.",
            )
        if body[0] != 2 * count or len(body) != 1 + 2 * count:
            raise ModbusError("Register response size does not match the request.")
        return struct.unpack(f">{count}H", body[1:])

    def read_status(self) -> dict[str, object]:
        serial_words = self._read_input_registers(SERIAL_ADDRESS, SERIAL_COUNT)
        data = self._read_input_registers(DATA_ADDRESS, DATA_COUNT)

        def u32(offset: int) -> int:
            # Sungrow sends 32-bit values low word first.
            return data[offset] | data[offset + 1] << 16

        def signed(value: int) -> int:
            return value - 0x10000 if value >= 0x8000 else value

        serial = b"".join(struct.pack(">H", word) for word in serial_words)
        state_code = data[38]
        return {
            "serial": serial.decode("ascii", "replace").strip("\x00 "),
            "device_type": data[0],
            "model": f"Sungrow inverter (type 0x{data[0]:04X})",
            "nominal_power_kw": data[1] / 10,
            "state_code": state_code,
            "state": WORK_STATES.get(state_code, f"Unknown state 0x{state_code:04X}"),
            "active_power_watts": u32(31),
            "dc_power_watts": u32(17),
            "daily_yield_kwh": data[3] / 10,
            "total_yield_kwh": u32(4),
            "internal_temperature_c": signed(data[8]) / 10,
            "grid_voltage_v": data[19] / 10,
            "grid_frequency_hz": data[36] / 10,
            "mppt": [
                {"voltage_v": data[11] / 10, "current_a": data[12] / 10},
                {"voltage_v": data[13] / 10, "current_a": data[14] / 10},
            ],
        }


class GenerationGate:
    """Pure hold/hysteresis decision; the caller supplies monotonic time.

    Active means the gated station must be held off. An unknown reading counts
    as not generating, so a lost inverter fails safe after the off hold time.
    """

    def __init__(self, config: GateConfig) -> None:
        self.config = config
        self.active: bool | None = None
        self._candidate_since: float | None = None

    def update(self, power_watts: float | None, now: float) -> bool:
        if not math.isfinite(now):
            raise ValueError("Monotonic time must be a finite number.")
        if power_watts is not None and (
            isinstance(power_watts, bool) or not isinstance(power_watts, (int, float))
            or not math.isfinite(power_watts) or power_watts < 0
        ):
            raise ValueError("Generation must be unknown or a non-negative finite number of watts.")
        generating = power_watts is not None and power_watts >= self.config.resume_above_watts
        low = power_watts is None or power_watts < self.config.off_below_watts
        if self.active is None:
            # The first reading decides immediately so a restart cannot run the station at night.
            self.active = not generating
            return self.active
        candidate = generating if self.active else low
        hold = (self.config.resume_hold_minutes if self.active else self.config.off_hold_minutes) * 60
        if not candidate:
            self._candidate_since = None
        elif self._candidate_since is None:
            self._candidate_since = now
        elif now - self._candidate_since >= hold:
            self.active = not self.active
            self._candidate_since = None
        return self.active


class InverterMonitor:
    """Background polling owner; snapshot() and gate_state() never touch the network."""

    def __init__(
        self, config: InverterConfig,
        reader: Callable[[], dict[str, object]] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.config = config
        self.inverter = SungrowInverter(config.host, config.port, config.unit_id)
        self.reader = self.inverter.read_status if reader is None else reader
        self.clock = clock
        self.gates = {gate.channel: GenerationGate(gate) for gate in config.gates}
        self.lock = threading.Lock()
        self.reading: dict[str, object] | None = None
        self.error = ""
        self.updated: str | None = None
        self.last_power: float | None = None
        self.last_poll = float("-inf")
        self.worker: threading.Thread | None = None

    def poll_now(self) -> None:
        """One blocking read; call at startup so the gates are decided before scheduling."""
        try:
            reading = self.reader()
        except (OSError, ValueError) as exc:
            power = None
            with self.lock:
                self.error = str(exc)
        else:
            power = reading["active_power_watts"]
            if not isinstance(power, (int, float)) or type(power) is bool:
                power = None
            with self.lock:
                self.reading = reading
                self.error = ""
                self.updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.lock:
            for gate in self.gates.values():
                gate.update(power, self.clock())
            self.last_power = power
            self.last_poll = self.clock()

    def poll_due(self) -> None:
        with self.lock:
            if self.worker is not None and self.worker.is_alive():
                return
            if self.clock() - self.last_poll < POLL_SECONDS:
                return
            self.worker = threading.Thread(target=self.poll_now, daemon=True)
            self.worker.start()

    def gate_states(self) -> dict[int, bool]:
        """Decided holds only; a station is absent until its first reading arrives."""
        with self.lock:
            return {
                channel: gate.active for channel, gate in self.gates.items() if gate.active is not None
            }

    def apply_gate(self, gate: GateConfig) -> InverterConfig:
        """Add or retune one station live; an added gate is decided by the last reading."""
        with self.lock:
            existing = self.gates.get(gate.channel)
            if existing is None:
                added = GenerationGate(gate)
                if self.last_poll != float("-inf"):
                    added.update(self.last_power, self.clock())
                self.gates[gate.channel] = added
            else:
                # Keep the hold state and timers; only the thresholds change.
                existing.config = gate
            others = tuple(item for item in self.config.gates if item.channel != gate.channel)
            self.config = replace(self.config, gates=tuple(sorted(
                (*others, gate), key=lambda item: item.channel,
            )))
            return self.config

    def remove_gate(self, channel: int) -> InverterConfig:
        with self.lock:
            if channel not in self.gates:
                raise ValueError("This station has no solar gate.")
            del self.gates[channel]
            self.config = replace(self.config, gates=tuple(
                gate for gate in self.config.gates if gate.channel != channel
            ))
            return self.config

    def status(self) -> dict[str, object]:
        with self.lock:
            return {
                "configured": True,
                "host": self.config.host,
                "port": self.config.port,
                "unit_id": self.config.unit_id,
                "reading": None if self.reading is None else dict(self.reading),
                "read_error": self.error,
                "updated": self.updated,
                "gates": [
                    {**encode_gate(gate.config), "active": gate.active}
                    for _, gate in sorted(self.gates.items())
                ],
            }


def main() -> None:
    from service import DEFAULT_CONFIG

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    commands = parser.add_subparsers(dest="command", required=True)
    assign = commands.add_parser("assign", help="Record the inverter address for the next controller restart")
    assign.add_argument("host")
    assign.add_argument("--port", type=int, default=502)
    assign.add_argument("--unit-id", type=int, default=1)
    commands.add_parser("unassign", help="Remove the inverter and any solar gate while the controller is stopped")
    gate = commands.add_parser("gate", help="Hold one appliance station off while the inverter is not generating")
    gate.add_argument("station", type=int, choices=range(9, 25), help="Station number as shown in the app")
    gate.add_argument("--off-below", type=int, default=100, help="Watts treated as not generating (default 100)")
    gate.add_argument("--off-hold", type=int, default=10, help="Minutes below the threshold before the hold (default 10)")
    gate.add_argument("--resume-above", type=int, default=300, help="Watts treated as generating again (default 300)")
    gate.add_argument("--resume-hold", type=int, default=5, help="Minutes above the threshold before release (default 5)")
    ungate = commands.add_parser("ungate", help="Remove one station's solar gate while the controller is stopped")
    ungate.add_argument("station", type=int, choices=range(9, 25))
    commands.add_parser("show", help="Show the saved inverter settings")
    commands.add_parser("read", help="Read live inverter data once; no controller required")
    args = parser.parse_args()
    config = args.config.expanduser()
    path = inverter_path(config)
    try:
        if args.command == "show":
            print(json.dumps(encode_config(load_config(path)), indent=2))
            return
        if args.command == "read":
            saved = load_config(path)
            print(json.dumps(SungrowInverter(saved.host, saved.port, saved.unit_id).read_status(), indent=2))
            return
        # Use the same settings lock as the service, including custom socket paths.
        with config.with_name(config.name + ".service.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError("Stop the controller service before changing inverter settings.") from None
            if args.command == "assign":
                previous = load_config(path).gates if path.exists() else ()
                saved = decode_config(encode_config(InverterConfig(args.host, args.port, args.unit_id, previous)))
                _save_json(path, encode_config(saved))
                print("Inverter saved. Restart the controller service to start monitoring.")
            elif args.command == "unassign":
                path.unlink(missing_ok=True)
                print("Inverter and solar gates removed. Restart the controller service.")
            else:
                saved = load_config(path)
                channel = args.station - 1
                gates = tuple(gate for gate in saved.gates if gate.channel != channel)
                if args.command == "ungate":
                    if len(gates) == len(saved.gates):
                        raise ValueError("This station has no solar gate.")
                else:
                    gates = (*gates, GateConfig(
                        channel, args.off_below, args.off_hold, args.resume_above, args.resume_hold,
                    ))
                updated = decode_config(encode_config(replace(saved, gates=gates)))
                _save_json(path, encode_config(updated))
                print(f"Solar gate removed from station {args.station}. Restart the controller service."
                      if args.command == "ungate" else
                      f"Solar gate saved for station {args.station}. Restart the controller service.")
    except FileNotFoundError:
        parser.exit(1, "No inverter is assigned. Run the assign command first.\n")
    except (OSError, ValueError, UnicodeError) as error:
        parser.exit(1, f"Setup failed: {error}\n")


if __name__ == "__main__":
    main()
