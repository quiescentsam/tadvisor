"""Smoke tests for ``decide`` / agent pipeline (mock LLM, no network)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("MOCK_LLM", "true")
# Avoid Langfuse HTTP during unit tests if credentials exist in ``.env``.
os.environ["LANGFUSE_TRACING"] = "false"

from agents.decide import decide
from schemas.agent.outputs import FinalTradingDecision, PortfolioState


class TestOrchestrator(unittest.TestCase):
    def setUp(self) -> None:
        from config.settings import get_settings

        get_settings.cache_clear()

    def test_run_returns_final_schema(self) -> None:
        pf = PortfolioState(
            equity=500_000.0,
            cash=500_000.0,
            symbol="TEST",
            position_quantity=0.0,
            max_position_fraction=0.15,
            risk_budget_fraction=0.04,
        )
        out = decide(pf)
        self.assertIsInstance(out, FinalTradingDecision)
        self.assertIn(out.decision, ("BUY", "SELL", "HOLD"))
        self.assertGreaterEqual(out.confidence, 0.0)
        self.assertLessEqual(out.confidence, 1.0)
        self.assertTrue(out.market_summary)
        self.assertTrue(out.risk_summary)
        outlook = out.price_outlook
        self.assertEqual(outlook.current.percent_change, 0.0)
        for field in ("current", "day_7", "day_30", "day_90", "day_365"):
            entry = getattr(outlook, field)
            self.assertGreater(entry.value, 0.0)
            self.assertGreaterEqual(entry.confidence, 0.0)
            self.assertLessEqual(entry.confidence, 1.0)
        base = outlook.current.value
        for field in ("day_7", "day_30", "day_90", "day_365"):
            entry = getattr(outlook, field)
            expected_pct = round(((entry.value - base) / base) * 100.0, 2)
            self.assertAlmostEqual(entry.percent_change, expected_pct)


if __name__ == "__main__":
    unittest.main()
