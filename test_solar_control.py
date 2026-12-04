import unittest

from solar_control import SolarThresholds, heating_requested


class SolarDecisionTests(unittest.TestCase):
    def test_difference_hysteresis_and_maximum_spa_temperature(self):
        thresholds = SolarThresholds()
        self.assertFalse(heating_requested(thresholds, 27.9, 25, False))
        self.assertTrue(heating_requested(thresholds, 28, 25, False))
        self.assertTrue(heating_requested(thresholds, 27.5, 25, True))
        self.assertFalse(heating_requested(thresholds, 27, 25, True))
        self.assertFalse(heating_requested(thresholds, 40, 30, True))
        self.assertFalse(heating_requested(thresholds, 40, 30, False))

    def test_custom_thresholds_and_invalid_data(self):
        thresholds = SolarThresholds(start_difference=5, stop_difference=1, maximum_spa_temperature=28)
        self.assertTrue(heating_requested(thresholds, 30, 25, False))
        self.assertFalse(heating_requested(thresholds, 29, 28, True))
        for kwargs in (
            {"start_difference": 2, "stop_difference": 2},
            {"start_difference": float("nan")},
            {"stop_difference": -1},
            {"maximum_spa_temperature": True},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                SolarThresholds(**kwargs)
        for invalid in (None, float("nan"), float("inf"), True):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                heating_requested(thresholds, invalid, 25, False)


if __name__ == "__main__":
    unittest.main()
