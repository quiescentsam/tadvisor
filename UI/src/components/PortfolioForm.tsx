"use client";

import type { PortfolioRequest } from "@/lib/types";

type PortfolioFormProps = {
  value: PortfolioRequest;
  onChange: (next: PortfolioRequest) => void;
  disabled?: boolean;
};

const inputCls =
  "mt-1 w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 shadow-sm focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/30 disabled:opacity-60 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100";

const labelCls = "block text-sm font-medium text-zinc-700 dark:text-zinc-300";

function numField(
  key: keyof PortfolioRequest,
  label: string,
  value: PortfolioRequest,
  onChange: (next: PortfolioRequest) => void,
  opts?: { min?: number; max?: number; step?: number; disabled?: boolean },
) {
  return (
    <label className={labelCls}>
      {label}
      <input
        type="number"
        className={inputCls}
        value={value[key] ?? ""}
        min={opts?.min}
        max={opts?.max}
        step={opts?.step ?? "any"}
        disabled={opts?.disabled}
        onChange={(e) => {
          const raw = e.target.value;
          const parsed = raw === "" ? 0 : Number(raw);
          onChange({ ...value, [key]: Number.isFinite(parsed) ? parsed : 0 });
        }}
      />
    </label>
  );
}

export function PortfolioForm({ value, onChange, disabled }: PortfolioFormProps) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      <label className={labelCls}>
        Symbol
        <input
          type="text"
          className={inputCls}
          value={value.symbol}
          disabled={disabled}
          onChange={(e) => onChange({ ...value, symbol: e.target.value.toUpperCase() })}
        />
      </label>

      {numField("equity", "Equity", value, onChange, { min: 0.01, disabled })}
      {numField("cash", "Cash", value, onChange, { min: 0, disabled })}
      {numField("position_quantity", "Position quantity", value, onChange, { disabled })}

      <label className={labelCls}>
        Avg entry price
        <input
          type="number"
          className={inputCls}
          value={value.avg_entry_price ?? ""}
          min={0}
          step="any"
          disabled={disabled}
          placeholder="Optional"
          onChange={(e) => {
            const raw = e.target.value;
            onChange({
              ...value,
              avg_entry_price: raw === "" ? null : Number(raw),
            });
          }}
        />
      </label>

      {numField("max_position_fraction", "Max position fraction", value, onChange, {
        min: 0,
        max: 1,
        step: 0.01,
        disabled,
      })}
      {numField("risk_budget_fraction", "Risk budget fraction", value, onChange, {
        min: 0,
        max: 1,
        step: 0.01,
        disabled,
      })}
    </div>
  );
}
