"use client";

import { Fragment, useMemo, useState } from "react";

import type { LedgerPayload, Position } from "@/lib/ledgerTypes";
import { deltaClass, fmtNum, fmtPct, fmtUsd, traderDecision } from "@/lib/format";

function Stat({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="rounded-xl border border-zinc-200/80 bg-white/80 p-4 shadow-sm backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/60">
      <p className="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
        {label}
      </p>
      <p className="mt-1 font-mono text-lg font-semibold text-zinc-900 dark:text-zinc-50">
        {value}
      </p>
      {sub ? (
        <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">{sub}</p>
      ) : null}
    </div>
  );
}

function TableShell({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="overflow-hidden rounded-xl border border-zinc-200/80 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-950/40">
      <div className="border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
        <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">{title}</h2>
      </div>
      <div className="max-h-[420px] overflow-auto">{children}</div>
    </section>
  );
}

export function LedgerViewer({ data }: { data: LedgerPayload }) {
  const b = data.book;
  const [decOpen, setDecOpen] = useState<number | null>(null);

  const positionsSorted = useMemo(
    () => [...data.positions].sort((a, c) => a.symbol.localeCompare(c.symbol)),
    [data.positions],
  );

  const tradesSorted = useMemo(
    () => [...data.trades].sort((a, c) => c.ts.localeCompare(a.ts)),
    [data.trades],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
            {b?.portfolio_name || data.slug}
          </h2>
          <p className="font-mono text-sm text-zinc-500 dark:text-zinc-400">
            {b?.portfolio_id ?? data.slug}
          </p>
        </div>
        <p className="text-xs text-zinc-400">
          Files: {data.files_present.length ? data.files_present.join(", ") : "none"}
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Cash" value={fmtUsd(b?.cash ?? 0)} />
        <Stat
          label="Equity (approx)"
          value={fmtUsd(data.derived.equity)}
          sub={`Positions MV ${fmtUsd(data.derived.positions_market_value)}`}
        />
        <Stat
          label="Unrealized (approx)"
          value={fmtUsd(data.derived.unrealized_approx)}
          sub={`Drawdown ${fmtPct(data.derived.drawdown)}`}
        />
        <Stat
          label="Realized / Fees"
          value={fmtUsd(b?.realized_pnl ?? 0)}
          sub={`Fees paid ${fmtUsd(b?.fees_paid ?? 0)} · trade_seq ${b?.trade_seq ?? "—"}`}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <TableShell title="Positions">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 z-10 bg-zinc-50/95 text-xs uppercase text-zinc-500 backdrop-blur dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Qty</th>
                <th className="px-4 py-2 font-medium">Avg</th>
                <th className="px-4 py-2 font-medium">Mark</th>
                <th className="px-4 py-2 font-medium">Notional</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {positionsSorted.map((p) => {
                const px = p.mark_price ?? p.avg_entry_price ?? 0;
                const notion = p.quantity * px;
                return (
                  <tr key={p.symbol} className="hover:bg-zinc-50/80 dark:hover:bg-zinc-900/50">
                    <td className="px-4 py-2 font-medium text-zinc-900 dark:text-zinc-100">
                      {p.symbol}
                    </td>
                    <td className="px-4 py-2 font-mono text-zinc-700 dark:text-zinc-300">
                      {fmtNum(p.quantity, 6)}
                    </td>
                    <td className="px-4 py-2 font-mono text-zinc-600 dark:text-zinc-400">
                      {p.avg_entry_price == null ? "—" : fmtUsd(p.avg_entry_price, 4)}
                    </td>
                    <td className="px-4 py-2 font-mono text-zinc-600 dark:text-zinc-400">
                      {p.mark_price == null ? "—" : fmtUsd(p.mark_price, 4)}
                    </td>
                    <td className="px-4 py-2 font-mono text-zinc-700 dark:text-zinc-300">
                      {fmtUsd(notion, 2)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableShell>

        <TableShell title="Trades (recent first)">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 z-10 bg-zinc-50/95 text-xs uppercase text-zinc-500 backdrop-blur dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Time</th>
                <th className="px-4 py-2 font-medium">Sym</th>
                <th className="px-4 py-2 font-medium">Side</th>
                <th className="px-4 py-2 font-medium">Qty</th>
                <th className="px-4 py-2 font-medium">Price</th>
                <th className="px-4 py-2 font-medium">Fees</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {tradesSorted.map((t) => (
                <tr key={t.trade_id} className="hover:bg-zinc-50/80 dark:hover:bg-zinc-900/50">
                  <td className="whitespace-nowrap px-4 py-2 font-mono text-xs text-zinc-600 dark:text-zinc-400">
                    {t.ts ? t.ts.slice(0, 19).replace("T", " ") : "—"}
                  </td>
                  <td className="px-4 py-2 font-medium">{t.symbol}</td>
                  <td className="px-4 py-2">
                    <span
                      className={
                        t.side === "BUY"
                          ? "text-emerald-700 dark:text-emerald-400"
                          : t.side === "SELL"
                            ? "text-rose-700 dark:text-rose-400"
                            : ""
                      }
                    >
                      {t.side}
                    </span>
                  </td>
                  <td className="px-4 py-2 font-mono">{fmtNum(t.quantity, 6)}</td>
                  <td className="px-4 py-2 font-mono">{fmtUsd(t.price, 4)}</td>
                  <td className="px-4 py-2 font-mono">{fmtUsd(t.fees, 4)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableShell>
      </div>

      {data.active_trades.length > 0 ? (
        <TableShell title="Active trades">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 bg-zinc-50/95 text-xs uppercase text-zinc-500 dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">ID</th>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.active_trades.map((t) => (
                <tr key={t.trade_id}>
                  <td className="px-4 py-2 font-mono text-xs">{t.trade_id}</td>
                  <td className="px-4 py-2">{t.symbol}</td>
                  <td className="px-4 py-2">{t.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableShell>
      ) : null}

      {data.agent_decisions.length > 0 ? (
        <TableShell title="Agent decisions">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 z-10 bg-zinc-50/95 text-xs uppercase text-zinc-500 backdrop-blur dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Step</th>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Decision</th>
                <th className="px-4 py-2 font-medium">Time</th>
                <th className="px-4 py-2 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.agent_decisions.map((d) => (
                <Fragment key={`${d.step}-${d.symbol}-${d.ts}`}>
                  <tr className="hover:bg-zinc-50/80 dark:hover:bg-zinc-900/50">
                    <td className="px-4 py-2 font-mono">{d.step}</td>
                    <td className="px-4 py-2 font-medium">{d.symbol}</td>
                    <td className="px-4 py-2">{traderDecision(d)}</td>
                    <td className="px-4 py-2 font-mono text-xs text-zinc-600 dark:text-zinc-400">
                      {d.ts ? d.ts.slice(0, 19).replace("T", " ") : "—"}
                    </td>
                    <td className="px-4 py-2 text-right">
                      <button
                        type="button"
                        className="text-xs font-medium text-indigo-600 hover:underline dark:text-indigo-400"
                        onClick={() => setDecOpen((v) => (v === d.step ? null : d.step))}
                      >
                        {decOpen === d.step ? "Hide JSON" : "JSON"}
                      </button>
                    </td>
                  </tr>
                  {decOpen === d.step ? (
                    <tr>
                      <td colSpan={5} className="bg-zinc-50/90 px-4 py-3 dark:bg-zinc-900/80">
                        <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all font-mono text-[11px] leading-relaxed text-zinc-700 dark:text-zinc-300">
                          {JSON.stringify(
                            { research: d.research, risk: d.risk, trader: d.trader },
                            null,
                            2,
                          )}
                        </pre>
                      </td>
                    </tr>
                  ) : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </TableShell>
      ) : null}

      {data.positions_history.length > 0 ? (
        <TableShell title="Position history (tail)">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 bg-zinc-50/95 text-xs uppercase text-zinc-500 dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Cycle</th>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Qty</th>
                <th className="px-4 py-2 font-medium">Mark</th>
                <th className="px-4 py-2 font-medium">Run</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {data.positions_history.slice(-80).map((h, i) => (
                <tr
                  key={`${h.correlation_id}-${h.cycle_ts}-${h.symbol}-${i}`}
                  className="hover:bg-zinc-50/80 dark:hover:bg-zinc-900/50"
                >
                  <td className="whitespace-nowrap px-4 py-2 font-mono text-xs">
                    {h.cycle_ts.slice(0, 19).replace("T", " ")}
                  </td>
                  <td className="px-4 py-2 font-medium">{h.symbol}</td>
                  <td className="px-4 py-2 font-mono">{fmtNum(h.quantity, 4)}</td>
                  <td className="px-4 py-2 font-mono">
                    {h.mark_price == null ? "—" : fmtUsd(h.mark_price, 4)}
                  </td>
                  <td className="px-4 py-2 font-mono text-xs text-zinc-500">{h.run_window_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableShell>
      ) : null}
    </div>
  );
}

function posMap(positions: Position[]): Map<string, Position> {
  const m = new Map<string, Position>();
  for (const p of positions) m.set(p.symbol, p);
  return m;
}

export function LedgerCompare({ a, b }: { a: LedgerPayload; b: LedgerPayload }) {
  const symbols = useMemo(() => {
    const s = new Set<string>();
    for (const p of a.positions) s.add(p.symbol);
    for (const p of b.positions) s.add(p.symbol);
    return [...s].sort((x, y) => x.localeCompare(y));
  }, [a.positions, b.positions]);

  const ma = useMemo(() => posMap(a.positions), [a.positions]);
  const mb = useMemo(() => posMap(b.positions), [b.positions]);

  const rows = [
    { label: "Cash", av: a.book?.cash ?? 0, bv: b.book?.cash ?? 0 },
    { label: "Equity (approx)", av: a.derived.equity, bv: b.derived.equity },
    { label: "Positions MV", av: a.derived.positions_market_value, bv: b.derived.positions_market_value },
    {
      label: "Unrealized (approx)",
      av: a.derived.unrealized_approx,
      bv: b.derived.unrealized_approx,
    },
    { label: "Realized PnL", av: a.book?.realized_pnl ?? 0, bv: b.book?.realized_pnl ?? 0 },
    { label: "Fees paid", av: a.book?.fees_paid ?? 0, bv: b.book?.fees_paid ?? 0 },
    { label: "Drawdown (approx)", av: a.derived.drawdown, bv: b.derived.drawdown },
    { label: "Trade count", av: a.trades.length, bv: b.trades.length },
    { label: "Decision rows", av: a.agent_decisions.length, bv: b.agent_decisions.length },
  ];

  return (
    <div className="space-y-6">
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-zinc-200/80 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-950/60">
          <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">Ledger A</p>
          <p className="mt-1 text-lg font-semibold text-zinc-900 dark:text-zinc-50">
            {a.book?.portfolio_name ?? a.slug}
          </p>
          <p className="font-mono text-xs text-zinc-500">{a.book?.portfolio_id ?? a.slug}</p>
        </div>
        <div className="rounded-xl border border-zinc-200/80 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-950/60">
          <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">Ledger B</p>
          <p className="mt-1 text-lg font-semibold text-zinc-900 dark:text-zinc-50">
            {b.book?.portfolio_name ?? b.slug}
          </p>
          <p className="font-mono text-xs text-zinc-500">{b.book?.portfolio_id ?? b.slug}</p>
        </div>
      </div>

      <section className="overflow-hidden rounded-xl border border-zinc-200/80 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-950/40">
        <div className="border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">Book & activity summary</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="bg-zinc-50 text-xs uppercase text-zinc-500 dark:bg-zinc-900 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Metric</th>
                <th className="px-4 py-2 font-medium">A</th>
                <th className="px-4 py-2 font-medium">B</th>
                <th className="px-4 py-2 font-medium">B − A</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {rows.map((r) => {
                const d = r.bv - r.av;
                const isPct = r.label.startsWith("Drawdown");
                const fmt = (v: number) =>
                  isPct ? fmtPct(v) : r.label.includes("count") ? String(Math.round(v)) : fmtUsd(v);
                return (
                  <tr key={r.label}>
                    <td className="px-4 py-2 font-medium text-zinc-800 dark:text-zinc-200">{r.label}</td>
                    <td className="px-4 py-2 font-mono text-zinc-700 dark:text-zinc-300">{fmt(r.av)}</td>
                    <td className="px-4 py-2 font-mono text-zinc-700 dark:text-zinc-300">{fmt(r.bv)}</td>
                    <td className={`px-4 py-2 font-mono ${deltaClass(d)}`}>{fmt(d)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="overflow-hidden rounded-xl border border-zinc-200/80 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-950/40">
        <div className="border-b border-zinc-100 px-4 py-3 dark:border-zinc-800">
          <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">Positions by symbol</h2>
        </div>
        <div className="max-h-[480px] overflow-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 z-10 bg-zinc-50/95 text-xs uppercase text-zinc-500 backdrop-blur dark:bg-zinc-900/95 dark:text-zinc-400">
              <tr>
                <th className="px-4 py-2 font-medium">Symbol</th>
                <th className="px-4 py-2 font-medium">Qty A</th>
                <th className="px-4 py-2 font-medium">Qty B</th>
                <th className="px-4 py-2 font-medium">ΔQty</th>
                <th className="px-4 py-2 font-medium">Mark A</th>
                <th className="px-4 py-2 font-medium">Mark B</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-100 dark:divide-zinc-800">
              {symbols.map((sym) => {
                const pa = ma.get(sym);
                const pb = mb.get(sym);
                const qa = pa?.quantity ?? 0;
                const qb = pb?.quantity ?? 0;
                const dq = qb - qa;
                return (
                  <tr key={sym}>
                    <td className="px-4 py-2 font-medium">{sym}</td>
                    <td className="px-4 py-2 font-mono">{fmtNum(qa, 6)}</td>
                    <td className="px-4 py-2 font-mono">{fmtNum(qb, 6)}</td>
                    <td className={`px-4 py-2 font-mono ${deltaClass(dq)}`}>{fmtNum(dq, 6)}</td>
                    <td className="px-4 py-2 font-mono">
                      {pa?.mark_price == null ? "—" : fmtUsd(pa.mark_price, 4)}
                    </td>
                    <td className="px-4 py-2 font-mono">
                      {pb?.mark_price == null ? "—" : fmtUsd(pb.mark_price, 4)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
