import fs from "node:fs/promises";
import path from "node:path";

import { parseCsv } from "./csv";
import type {
  AgentDecision,
  Book,
  LedgerPayload,
  Position,
  PositionHistoryRow,
  Trade,
} from "./ledgerTypes";
import { getLedgerBaseDir, ledgerDirForSlug } from "./ledgerPaths";

function num(raw: string | undefined, fallback = 0): number {
  if (raw === undefined || raw === "") return fallback;
  const n = Number(raw);
  return Number.isFinite(n) ? n : fallback;
}

function optNum(raw: string | undefined): number | null {
  if (raw === undefined || raw === "") return null;
  const n = Number(raw);
  return Number.isFinite(n) ? n : null;
}

function readBook(rows: Record<string, string>[]): Book | null {
  if (!rows.length) return null;
  const r = rows[0];
  return {
    portfolio_id: r.portfolio_id ?? "",
    portfolio_name: (r.portfolio_name ?? "").trim(),
    cash: num(r.cash),
    realized_pnl: num(r.realized_pnl),
    fees_paid: num(r.fees_paid),
    peak_equity: num(r.peak_equity),
    trade_seq: Math.trunc(num(r.trade_seq)),
  };
}

function readPositions(rows: Record<string, string>[]): Position[] {
  return rows
    .map((r) => ({
      symbol: (r.symbol ?? "").trim(),
      quantity: num(r.quantity),
      avg_entry_price: optNum(r.avg_entry_price),
      mark_price: optNum(r.mark_price),
      updated_at: (r.updated_at ?? "").trim() || null,
    }))
    .filter((p) => p.symbol);
}

function readTrades(rows: Record<string, string>[]): Trade[] {
  return rows.map((r) => ({
    trade_id: r.trade_id ?? "",
    symbol: (r.symbol ?? "").trim(),
    side: (r.side ?? "").trim(),
    quantity: num(r.quantity),
    price: num(r.price),
    fees: num(r.fees),
    ts: (r.ts ?? "").trim(),
    status: (r.status ?? "").trim(),
  }));
}

function readDecisions(rows: Record<string, string>[]): AgentDecision[] {
  return rows.map((r) => {
    let research: unknown = {};
    let risk: unknown = {};
    let trader: unknown = {};
    try {
      research = JSON.parse(r.research_json || "{}");
    } catch {
      research = { _parse_error: true, raw: r.research_json };
    }
    try {
      risk = JSON.parse(r.risk_json || "{}");
    } catch {
      risk = { _parse_error: true, raw: r.risk_json };
    }
    try {
      trader = JSON.parse(r.trader_json || "{}");
    } catch {
      trader = { _parse_error: true, raw: r.trader_json };
    }
    return {
      step: Math.trunc(num(r.step)),
      symbol: (r.symbol ?? "").trim(),
      ts: (r.ts ?? "").trim(),
      research,
      risk,
      trader,
    };
  });
}

function readHistory(rows: Record<string, string>[]): PositionHistoryRow[] {
  return rows.map((r) => ({
    cycle_ts: (r.cycle_ts ?? "").trim(),
    symbol: (r.symbol ?? "").trim(),
    quantity: num(r.quantity),
    avg_entry_price: optNum(r.avg_entry_price),
    mark_price: optNum(r.mark_price),
    correlation_id: (r.correlation_id ?? "").trim(),
    run_window_id: (r.run_window_id ?? "").trim(),
  }));
}

async function readFileIfExists(
  dir: string,
  name: string,
): Promise<{ name: string; text: string } | null> {
  const p = path.join(dir, name);
  try {
    const text = await fs.readFile(p, "utf8");
    return { name, text };
  } catch {
    return null;
  }
}

function positionsMarketValue(positions: Position[]): number {
  let total = 0;
  for (const p of positions) {
    if (p.quantity === 0) continue;
    const px = p.mark_price ?? p.avg_entry_price ?? 0;
    total += p.quantity * px;
  }
  return total;
}

function unrealizedApprox(positions: Position[]): number {
  let u = 0;
  for (const p of positions) {
    if (p.quantity === 0) continue;
    const mk = p.mark_price;
    const avg = p.avg_entry_price;
    if (mk == null || avg == null) continue;
    u += p.quantity * (mk - avg);
  }
  return u;
}

export async function loadLedgerPayload(slug: string): Promise<LedgerPayload> {
  const dir = ledgerDirForSlug(slug);
  const files_present: string[] = [];

  const bookF = await readFileIfExists(dir, "book.csv");
  const posF = await readFileIfExists(dir, "positions.csv");
  const tradesF = await readFileIfExists(dir, "trades.csv");
  const activeF = await readFileIfExists(dir, "active_trades.csv");
  const decF = await readFileIfExists(dir, "agent_decisions.csv");
  const histF = await readFileIfExists(dir, "positions_history.csv");

  const book = bookF ? readBook(parseCsv(bookF.text)) : null;
  if (bookF) files_present.push("book.csv");
  const positions = posF ? readPositions(parseCsv(posF.text)) : [];
  if (posF) files_present.push("positions.csv");
  const trades = tradesF ? readTrades(parseCsv(tradesF.text)) : [];
  if (tradesF) files_present.push("trades.csv");
  const active_trades = activeF ? readTrades(parseCsv(activeF.text)) : [];
  if (activeF) files_present.push("active_trades.csv");
  const agent_decisions = decF ? readDecisions(parseCsv(decF.text)) : [];
  if (decF) files_present.push("agent_decisions.csv");
  const positions_history = histF ? readHistory(parseCsv(histF.text)) : [];
  if (histF) files_present.push("positions_history.csv");

  const mv = positionsMarketValue(positions);
  const cash = book?.cash ?? 0;
  const equity = cash + mv;
  const peak = book?.peak_equity ?? equity;
  const drawdown = peak > 0 ? Math.max(0, 1 - equity / peak) : 0;

  return {
    slug,
    book,
    positions,
    trades,
    active_trades,
    agent_decisions,
    positions_history,
    derived: {
      positions_market_value: mv,
      equity,
      unrealized_approx: unrealizedApprox(positions),
      drawdown,
    },
    files_present,
  };
}

export async function listLedgerSlugs(): Promise<string[]> {
  const base = getLedgerBaseDir();
  let names: string[] = [];
  try {
    names = await fs.readdir(base);
  } catch {
    return [];
  }
  const out: string[] = [];
  for (const name of names) {
    if (name.startsWith(".")) continue;
    const sub = path.join(base, name);
    try {
      const st = await fs.stat(sub);
      if (!st.isDirectory()) continue;
      const bookPath = path.join(sub, "book.csv");
      await fs.access(bookPath);
      out.push(name);
    } catch {
      continue;
    }
  }
  return out.sort((a, b) => a.localeCompare(b));
}
