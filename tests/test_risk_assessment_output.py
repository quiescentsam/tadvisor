"""RiskAssessmentOutput schema normalization."""

from __future__ import annotations

import unittest

from schemas.agent.outputs import RiskAssessmentOutput, RiskFlags


class TestRiskAssessmentOutput(unittest.TestCase):
    def _base(self, **overrides: object) -> RiskAssessmentOutput:
        payload = {
            "max_allowed_size_fraction": 0.2,
            "recommended_size_fraction": 0.05,
            "volatility_estimate": 0.15,
            "drawdown_estimate": 0.03,
            "flags": RiskFlags(),
            "safe_to_trade": True,
            "rationale": "ok",
        }
        payload.update(overrides)
        return RiskAssessmentOutput.model_validate(payload)

    def test_accepts_decimal_fractions(self) -> None:
        out = self._base()
        self.assertEqual(out.volatility_estimate, 0.15)
        self.assertEqual(out.drawdown_estimate, 0.03)

    def test_normalizes_percent_style_llm_values(self) -> None:
        out = self._base(volatility_estimate=15, drawdown_estimate=10)
        self.assertAlmostEqual(out.volatility_estimate, 0.15)
        self.assertAlmostEqual(out.drawdown_estimate, 0.10)


if __name__ == "__main__":
    unittest.main()
