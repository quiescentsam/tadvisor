"""Smoke tests for orchestrator (mock LLM, no network)."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("MOCK_LLM", "true")

from orchestrator.trading_orchestrator import TradingOrchestrator
from schemas.agent_outputs import FinalTradingDecision, PortfolioState


class TestOrchestrator(unittest.TestCase):
    def test_run_returns_final_schema(self) -> None:
        pf = PortfolioState(
            equity=500_000.0,
            cash=500_000.0,
            symbol="TEST",
            position_quantity=0.0,
            max_position_fraction=0.15,
            risk_budget_fraction=0.04,
        )
        orch = TradingOrchestrator()
        out = orch.run(pf)
        self.assertIsInstance(out, FinalTradingDecision)
        self.assertIn(out.decision, ("BUY", "SELL", "HOLD"))
        self.assertGreaterEqual(out.confidence, 0.0)
        self.assertLessEqual(out.confidence, 1.0)
        self.assertTrue(out.market_summary)
        self.assertTrue(out.risk_summary)


if __name__ == "__main__":
    unittest.main()
