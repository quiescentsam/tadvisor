"""StockValueOutlook percent_change normalization."""

from __future__ import annotations

import unittest

from schemas.agent.outputs import StockValueOutlook, ValueWithConfidence


class TestStockValueOutlook(unittest.TestCase):
    def test_computes_percent_change_from_current(self) -> None:
        outlook = StockValueOutlook(
            current=ValueWithConfidence(value=100.0, confidence=0.9),
            day_7=ValueWithConfidence(value=105.0, confidence=0.7),
            day_30=ValueWithConfidence(value=110.0, confidence=0.6),
            day_90=ValueWithConfidence(value=95.0, confidence=0.5),
            day_365=ValueWithConfidence(value=120.0, confidence=0.4),
        )
        self.assertEqual(outlook.current.percent_change, 0.0)
        self.assertAlmostEqual(outlook.day_7.percent_change, 5.0)
        self.assertAlmostEqual(outlook.day_30.percent_change, 10.0)
        self.assertAlmostEqual(outlook.day_90.percent_change, -5.0)
        self.assertAlmostEqual(outlook.day_365.percent_change, 20.0)


if __name__ == "__main__":
    unittest.main()
