export type PortfolioRequest = {
  equity: number;
  cash: number;
  symbol: string;
  position_quantity: number;
  avg_entry_price?: number | null;
  max_position_fraction: number;
  risk_budget_fraction: number;
};

export type FinalTradingDecision = {
  decision: "BUY" | "SELL" | "HOLD";
  confidence: number;
  reasoning: string;
  risk_summary: string;
  market_summary: string;
  price_outlook?: Record<string, unknown>;
};

export type DecideStreamStage =
  | "coordinator"
  | "coordinator_reject"
  | "research_stub"
  | "risk_stub"
  | "market_researcher"
  | "risk_advisor"
  | "senior_trader"
  | "senior_stub"
  | "done"
  | "error";

export type DecideStreamEvent = {
  stage: DecideStreamStage;
  payload: Record<string, unknown>;
};

export const DEFAULT_PORTFOLIO: PortfolioRequest = {
  equity: 1_000_000,
  cash: 1_000_000,
  symbol: "AAPL",
  position_quantity: 0,
  avg_entry_price: null,
  max_position_fraction: 0.2,
  risk_budget_fraction: 0.05,
};
