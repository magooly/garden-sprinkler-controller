"""Solar heating decisions; does not communicate with or control devices."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class SolarThresholds:
    start_difference: float = 3.0
    stop_difference: float = 2.0
    maximum_spa_temperature: float = 30.0

    def __post_init__(self) -> None:
        values = (self.start_difference, self.stop_difference, self.maximum_spa_temperature)
        if any(isinstance(value, bool) or not isinstance(value, (int, float))
               or not math.isfinite(value) for value in values):
            raise ValueError("Solar thresholds must be finite numbers.")
        if not 0 <= self.stop_difference < self.start_difference:
            raise ValueError("The stop difference must be non-negative and below the start difference.")


def heating_requested(
    thresholds: SolarThresholds, collector_temperature: float, spa_temperature: float,
    currently_running: bool,
) -> bool:
    """Apply differential hysteresis and the spa temperature limit."""
    for value in (collector_temperature, spa_temperature):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("Both solar temperature readings must be valid finite numbers.")
    if type(currently_running) is not bool:
        raise ValueError("Current pump state must be a boolean.")
    if spa_temperature >= thresholds.maximum_spa_temperature:
        return False
    difference = collector_temperature - spa_temperature
    if currently_running:
        return difference > thresholds.stop_difference
    return difference >= thresholds.start_difference
