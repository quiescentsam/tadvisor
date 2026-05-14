export type Book = {
  portfolio_id: string;
  portfolio_name: string;
  cash: number;
  realized_pnl: number;
  fees_paid: number;
  peak_equity: number;
  trade_seq: number;
};

export type Position = {
  symbol: string;
  quantity: number;
  avg_entry_price: number | null;
  mark_price: number | null;
  updated_at: string | null;
};

export type Trade = {
  trade_id: string;
  symbol: string;
  side: string;
  quantity: number;
  price: number;
  fees: number;
  ts: string;
  status: string;
};

export type AgentDecision = {
  step: number;
  symbol: string;
  ts: string;
  research: unknown;
  risk: unknown;
  trader: unknown;
};

export type PositionHistoryRow = {
  cycle_ts: string;
  symbol: string;
  quantity: number;
  avg_entry_price: number | null;
  mark_price: number | null;
  correlation_id: string;
  run_window_id: string;
};

export type LedgerPayload = {
  slug: string;
  book: Book | null;
  positions: Position[];
  trades: Trade[];
  active_trades: Trade[];
  agent_decisions: AgentDecision[];
  positions_history: PositionHistoryRow[];
  derived: {
    positions_market_value: number;
    equity: number;
    unrealized_approx: number;
    drawdown: number;
  };
  files_present: string[];
};
