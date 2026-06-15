"use client";

import type { ReactNode } from "react";

import {
  fmtConfidence,
  fmtPctChange,
  fmtUsd,
  formatScalar,
  humanizeKey,
  isArrayOfObjects,
  isPlainObject,
} from "@/lib/format";

type JsonTableProps = {
  data: unknown;
  title?: string;
  compact?: boolean;
};

const tableCls = "w-full border-collapse text-sm";
const thCls =
  "border-b border-zinc-200 bg-zinc-50 px-3 py-2 text-left text-xs font-semibold uppercase tracking-wide text-zinc-500 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400";
const tdCls =
  "border-b border-zinc-100 px-3 py-2 align-top text-zinc-800 dark:border-zinc-800 dark:text-zinc-200";
const tdMonoCls = `${tdCls} font-mono text-xs`;

function formatCell(value: unknown): string {
  if (typeof value === "number" && Math.abs(value) <= 1 && !Number.isInteger(value)) {
    return fmtConfidence(value);
  }
  return formatScalar(value);
}

function ObjectTable({ data, compact }: { data: Record<string, unknown>; compact?: boolean }) {
  const entries = Object.entries(data);
  if (entries.length === 0) {
    return <p className="text-sm text-zinc-500">Empty object</p>;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
      <table className={tableCls}>
        <thead>
          <tr>
            <th className={thCls}>Field</th>
            <th className={thCls}>Value</th>
          </tr>
        </thead>
        <tbody>
          {entries.map(([key, value]) => (
            <tr key={key}>
              <td className={`${tdCls} w-1/3 font-medium text-zinc-600 dark:text-zinc-400`}>
                {humanizeKey(key)}
              </td>
              <td className={tdCls}>
                <CellValue value={value} compact={compact} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ArrayTable({ data }: { data: Record<string, unknown>[] }) {
  const columns = Array.from(
    new Set(data.flatMap((row) => Object.keys(row))),
  );

  return (
    <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
      <table className={tableCls}>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col} className={thCls}>
                {humanizeKey(col)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.map((row, idx) => (
            <tr key={idx}>
              {columns.map((col) => (
                <td key={col} className={tdCls}>
                  <CellValue value={row[col]} compact />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CellValue({ value, compact }: { value: unknown; compact?: boolean }) {
  if (value === null || value === undefined) {
    return <span className="text-zinc-400">—</span>;
  }

  if (isArrayOfObjects(value)) {
    return <ArrayTable data={value} />;
  }

  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-zinc-400">[]</span>;
    if (value.every((item) => typeof item !== "object" || item === null)) {
      return (
        <ul className="list-inside list-disc space-y-0.5 text-sm">
          {value.map((item, idx) => (
            <li key={idx}>{formatScalar(item)}</li>
          ))}
        </ul>
      );
    }
    return (
      <div className="space-y-2">
        {value.map((item, idx) => (
          <JsonTable key={idx} data={item} compact />
        ))}
      </div>
    );
  }

  if (isPlainObject(value)) {
    return <ObjectTable data={value} compact={compact} />;
  }

  if (typeof value === "string" && value.length > 120 && !compact) {
    return <p className="max-w-prose whitespace-pre-wrap text-sm leading-relaxed">{value}</p>;
  }

  return <span className={typeof value === "number" ? "font-mono text-xs" : ""}>{formatCell(value)}</span>;
}

const OUTLOOK_LABELS: Record<string, string> = {
  current: "Current",
  day_7: "7 days",
  day_30: "30 days",
  day_90: "90 days",
  day_365: "365 days",
};

export function PriceOutlookTable({ outlook }: { outlook: Record<string, unknown> }) {
  const horizons = ["current", "day_7", "day_30", "day_90", "day_365"].filter(
    (key) => key in outlook && isPlainObject(outlook[key]),
  );

  if (horizons.length === 0) {
    return <JsonTable data={outlook} compact />;
  }

  return (
    <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
      <table className={tableCls}>
        <thead>
          <tr>
            <th className={thCls}>Horizon</th>
            <th className={thCls}>Price</th>
            <th className={thCls}>Change</th>
            <th className={thCls}>Confidence</th>
          </tr>
        </thead>
        <tbody>
          {horizons.map((key) => {
            const row = outlook[key] as Record<string, unknown>;
            const value = typeof row.value === "number" ? row.value : null;
            const pct =
              typeof row.percent_change === "number" ? row.percent_change : null;
            const conf = typeof row.confidence === "number" ? row.confidence : null;

            return (
              <tr key={key}>
                <td className={tdCls}>{OUTLOOK_LABELS[key] ?? humanizeKey(key)}</td>
                <td className={tdMonoCls}>{value !== null ? fmtUsd(value) : "—"}</td>
                <td className={tdMonoCls}>
                  {key === "current" || pct === null
                    ? "—"
                    : fmtPctChange(pct)}
                </td>
                <td className={tdMonoCls}>{conf !== null ? fmtConfidence(conf) : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function JsonTable({ data, title, compact }: JsonTableProps) {
  if (data === null || data === undefined) {
    return null;
  }

  let body: ReactNode;
  if (isArrayOfObjects(data)) {
    body = <ArrayTable data={data} />;
  } else if (isPlainObject(data)) {
    body = <ObjectTable data={data} compact={compact} />;
  } else {
    body = <p className="text-sm">{formatScalar(data)}</p>;
  }

  return (
    <div className="space-y-2">
      {title ? (
        <h4 className="text-xs font-semibold uppercase tracking-wide text-zinc-500">{title}</h4>
      ) : null}
      {body}
    </div>
  );
}
