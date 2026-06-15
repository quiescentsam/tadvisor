"use client";

import { JsonTable, PriceOutlookTable } from "@/components/JsonTable";
import { fmtConfidence } from "@/lib/format";
import type { FinalTradingDecision } from "@/lib/types";

type DecisionResultProps = {
  decision: FinalTradingDecision | null;
};

const badgeColors: Record<FinalTradingDecision["decision"], string> = {
  BUY: "bg-emerald-100 text-emerald-900 ring-emerald-600/20 dark:bg-emerald-950/50 dark:text-emerald-100",
  SELL: "bg-rose-100 text-rose-900 ring-rose-600/20 dark:bg-rose-950/50 dark:text-rose-100",
  HOLD: "bg-amber-100 text-amber-900 ring-amber-600/20 dark:bg-amber-950/50 dark:text-amber-100",
};

const thCls =
  "border-b border-zinc-200 bg-zinc-50 px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400";
const tdCls =
  "border-b border-zinc-100 px-3 py-2 align-top text-zinc-800 dark:border-zinc-800 dark:text-zinc-200";

export function DecisionResult({ decision }: DecisionResultProps) {
  if (!decision) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-300 px-4 py-8 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
        Run a decision to see the final trading recommendation.
      </div>
    );
  }

  const priceOutlook = decision.price_outlook;

  return (
    <div className="space-y-5 rounded-xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
      <div className="flex flex-wrap items-center gap-3">
        <span
          className={`inline-flex rounded-full px-3 py-1 text-sm font-semibold ring-1 ring-inset ${badgeColors[decision.decision]}`}
        >
          {decision.decision}
        </span>
        <span className="text-sm text-zinc-600 dark:text-zinc-400">
          Confidence:{" "}
          <strong className="font-mono text-zinc-900 dark:text-zinc-100">
            {fmtConfidence(decision.confidence)}
          </strong>
        </span>
      </div>

      <JsonTable
        title="Decision summary"
        data={{
          decision: decision.decision,
          confidence: decision.confidence,
        }}
        compact
      />

      <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr>
              <th className={thCls}>Section</th>
              <th className={thCls}>Content</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className={`${tdCls} w-36 font-medium text-zinc-600 dark:text-zinc-400`}>
                Reasoning
              </td>
              <td className={`${tdCls} whitespace-pre-wrap leading-relaxed`}>
                {decision.reasoning}
              </td>
            </tr>
            <tr>
              <td className={`${tdCls} font-medium text-zinc-600 dark:text-zinc-400`}>
                Market summary
              </td>
              <td className={`${tdCls} whitespace-pre-wrap leading-relaxed`}>
                {decision.market_summary}
              </td>
            </tr>
            <tr>
              <td className={`${tdCls} font-medium text-zinc-600 dark:text-zinc-400`}>
                Risk summary
              </td>
              <td className={`${tdCls} whitespace-pre-wrap leading-relaxed`}>
                {decision.risk_summary}
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      {priceOutlook && typeof priceOutlook === "object" ? (
        <div className="space-y-2">
          <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">
            Price outlook
          </h3>
          <PriceOutlookTable outlook={priceOutlook as Record<string, unknown>} />
        </div>
      ) : null}

      <details className="text-sm">
        <summary className="cursor-pointer font-medium text-zinc-700 dark:text-zinc-300">
          Raw JSON
        </summary>
        <div className="mt-3">
          <JsonTable data={decision} compact />
        </div>
      </details>
    </div>
  );
}
