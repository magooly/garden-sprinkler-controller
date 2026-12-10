"""Current supervision tests: counting, unknown readings and watch pruning; no real plugs."""

import unittest

from current_guard import TRIP_SAMPLES, CurrentGuard
from tapo_plugs import Plug


def plugs_for(count: int = 2) -> tuple[Plug, ...]:
    return tuple(Plug(f"192.168.0.{50 + index}", f"aa:bb:cc:dd:ee:{index:02x}") for index in range(count))


class CurrentGuardTests(unittest.TestCase):
    def make_guard(self, readings: dict[int, object], clock: list[float]) -> CurrentGuard:
        def reader(plug: Plug) -> dict[str, object]:
            value = readings[int(plug.host.rsplit(".", 1)[1]) - 50 + 8]
            if isinstance(value, Exception):
                raise value
            return {"current_a": value}

        return CurrentGuard(plugs_for(), None, clock=lambda: clock[0], reader=reader)

    def test_two_consecutive_breaches_trip_once(self) -> None:
        clock = [0.0]
        readings = {8: 12.4}
        guard = self.make_guard(readings, clock)
        guard.set_watch({8: 11.0})
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {})
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {8: (12.4, 11.0)})
        # Trips are consumed; the count restarts afterwards.
        self.assertEqual(guard.trips(), {})
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {})

    def test_recovery_and_unknown_readings_do_not_trip(self) -> None:
        clock = [0.0]
        readings = {8: 12.0}
        guard = self.make_guard(readings, clock)
        guard.set_watch({8: 11.0})
        guard._poll({8: 11.0})
        readings[8] = 5.0  # recovery resets the count
        guard._poll({8: 11.0})
        readings[8] = 12.0
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {})
        readings[8] = OSError("plug offline")  # unknown neither advances nor resets
        guard._poll({8: 11.0})
        self.assertEqual(guard.readings[8]["error"], "plug offline")
        readings[8] = 12.0
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {8: (12.0, 11.0)})
        self.assertEqual(TRIP_SAMPLES, 2)

    def test_stopped_stations_are_forgotten(self) -> None:
        clock = [0.0]
        guard = self.make_guard({8: 12.0, 9: 3.0}, clock)
        guard.set_watch({8: 11.0, 9: 10.0})
        guard._poll({8: 11.0, 9: 10.0})
        self.assertEqual(guard.counts, {8: 1})
        guard.set_watch({9: 10.0})
        self.assertEqual(guard.counts, {})
        self.assertEqual(set(guard.readings), {9})
        # A breach counted before the station stopped cannot complete afterwards.
        guard._poll({8: 11.0})
        self.assertEqual(guard.trips(), {})

    def test_poll_due_rate_limits_and_requires_watched_stations(self) -> None:
        clock = [0.0]
        guard = self.make_guard({8: 1.0}, clock)
        guard.poll_due()
        self.assertIsNone(guard.worker)  # nothing watched
        guard.set_watch({8: 11.0})
        guard.poll_due()
        guard.worker.join(2)
        self.assertEqual(guard.readings[8]["current_a"], 1.0)
        finished = guard.worker
        guard.poll_due()  # within the check interval: no new worker
        self.assertIs(guard.worker, finished)
        clock[0] = 21.0
        guard.poll_due()
        guard.worker.join(2)


if __name__ == "__main__":
    unittest.main()
