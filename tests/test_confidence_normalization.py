"""FinalTradingDecision and ValueWithConfidence schema normalization."""

from __future__ import annotations

import unittest

from schemas.agent.outputs import FinalTradingDecision, ValueWithConfidence


class TestConfidenceNormalization(unittest.TestCase):
    def test_final_trading_decision_accepts_fraction_confidence(self) -> None:
        out = FinalTradingDecision.model_validate(
            {
                "decision": "BUY",
                "confidence": 0.7,
                "reasoning": "ok",
                "risk_summary": "ok",
                "market_summary": "ok",
                "price_outlook": {
                    "current": {"value": 100.0, "confidence": 0.8},
                    "day_7": {"value": 101.0, "confidence": 0.7},
                    "day_30": {"value": 102.0, "confidence": 0.6},
                    "day_90": {"value": 103.0, "confidence": 0.5},
                    "day_365": {"value": 104.0, "confidence": 0.4},
                },
            }
        )
        self.assertAlmostEqual(out.confidence, 0.7)
        self.assertAlmostEqual(out.price_outlook.current.confidence, 0.8)

    def test_final_trading_decision_normalizes_percent_style_llm_values(self) -> None:
        out = FinalTradingDecision.model_validate(
            {
                "decision": "BUY",
                "confidence": 70,
                "reasoning": "ok",
                "risk_summary": "ok",
                "market_summary": "ok",
                "price_outlook": {
                    "current": {"value": 136.13, "confidence": 80},
                    "day_7": {"value": 137.34, "confidence": 70},
                    "day_30": {"value": 138.56, "confidence": 60},
                    "day_90": {"value": 140.78, "confidence": 50},
                    "day_365": {"value": 142.01, "confidence": 40},
                },
            }
        )
        self.assertAlmostEqual(out.confidence, 0.7)
        self.assertAlmostEqual(out.price_outlook.current.confidence, 0.8)
        self.assertAlmostEqual(out.price_outlook.day_7.confidence, 0.7)
        self.assertAlmostEqual(out.price_outlook.day_365.confidence, 0.4)

    def test_value_with_confidence_normalizes_percent(self) -> None:
        entry = ValueWithConfidence.model_validate({"value": 100.0, "confidence": 85})
        self.assertAlmostEqual(entry.confidence, 0.85)


if __name__ == "__main__":
    unittest.main()
