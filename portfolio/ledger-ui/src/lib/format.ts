import type { LedgerPayload } from "@/lib/ledgerTypes";

export function fmtUsd(n: number, digits = 2): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

export function fmtNum(n: number, digits = 4): string {
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n);
}

export function fmtPct(n: number, digits = 2): string {
  return `${(n * 100).toFixed(digits)}%`;
}

export function traderDecision(d: LedgerPayload["agent_decisions"][0]): string {
  const t = d.trader;
  if (t && typeof t === "object" && "decision" in t) {
    const v = (t as { decision?: unknown }).decision;
    if (typeof v === "string") return v;
  }
  return "—";
}

export function deltaClass(delta: number): string {
  if (delta > 1e-9) return "text-emerald-600 dark:text-emerald-400";
  if (delta < -1e-9) return "text-rose-600 dark:text-rose-400";
  return "text-zinc-500 dark:text-zinc-500";
}
