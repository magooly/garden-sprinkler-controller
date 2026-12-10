"""Per-station current supervision for Tapo stations; read-only sampling, trips applied by the service.

This is load supervision, not electrical protection: detection takes tens of
seconds and depends on the plug answering over the LAN. Breakers, fuses and
the plug's own protection remain the only fast overcurrent devices.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Callable

from kasa import Credentials

from tapo_details import read_details
from tapo_plugs import Plug

CHECK_INTERVAL_SECONDS = 20
TRIP_SAMPLES = 2


class CurrentGuard:
    """Background reads of running, limited stations; trips() never touches the network."""

    def __init__(
        self, plugs: tuple[Plug | None, ...], credentials: Credentials | None,
        clock: Callable[[], float] = time.monotonic,
        reader: Callable[[Plug], dict[str, object]] | None = None,
    ) -> None:
        self.plugs = plugs
        self.credentials = credentials
        self.clock = clock
        self.reader = reader
        self.lock = threading.Lock()
        self.watched: dict[int, float] = {}
        self.counts: dict[int, int] = {}
        self.readings: dict[int, dict[str, object]] = {}
        self.tripped: dict[int, tuple[float, float]] = {}
        self.last_started = float("-inf")
        self.worker: threading.Thread | None = None

    def set_watch(self, limits: dict[int, float]) -> None:
        """Replace the watched running stations; stations that stopped are forgotten."""
        with self.lock:
            self.watched = dict(limits)
            for channel in list(self.counts):
                if channel not in limits:
                    del self.counts[channel]
            for channel in list(self.readings):
                if channel not in limits:
                    del self.readings[channel]

    def poll_due(self) -> None:
        with self.lock:
            if self.worker is not None and self.worker.is_alive():
                return
            if not self.watched or self.clock() - self.last_started < CHECK_INTERVAL_SECONDS:
                return
            self.last_started = self.clock()
            channels = dict(self.watched)
            self.worker = threading.Thread(target=self._poll, args=(channels,), daemon=True)
            self.worker.start()

    def _read(self, plug: Plug) -> dict[str, object]:
        if self.reader is not None:
            return self.reader(plug)
        return asyncio.run(read_details(plug, self.credentials))

    def _poll(self, channels: dict[int, float]) -> None:
        for channel, limit in channels.items():
            plug = self.plugs[channel - 8] if 0 <= channel - 8 < len(self.plugs) else None
            if plug is None or self.credentials is None and self.reader is None:
                continue
            try:
                details = self._read(plug)
            except OSError as error:
                logging.warning("Station %s current unavailable: %s", channel + 1, error)
                with self.lock:
                    # Unknown is not a breach; it does not advance or reset the count.
                    self.readings[channel] = {"current_a": None, "error": str(error)}
                continue
            amps = details.get("current_a")
            if isinstance(amps, bool) or not isinstance(amps, (int, float)):
                amps = None
            with self.lock:
                if channel not in self.watched:
                    continue
                self.readings[channel] = {"current_a": amps, "error": ""}
                if amps is None:
                    continue
                if amps > limit:
                    self.counts[channel] = self.counts.get(channel, 0) + 1
                    if self.counts[channel] >= TRIP_SAMPLES:
                        self.tripped[channel] = (float(amps), limit)
                        del self.counts[channel]
                else:
                    self.counts.pop(channel, None)

    def trips(self) -> dict[int, tuple[float, float]]:
        """Consume sustained-overcurrent decisions: channel -> (amps, limit)."""
        with self.lock:
            tripped, self.tripped = self.tripped, {}
            return tripped
