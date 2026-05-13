"use client";

import { useCallback, useEffect, useState } from "react";

import { LedgerCompare, LedgerViewer } from "@/components/LedgerDashboard";
import type { LedgerPayload } from "@/lib/ledgerTypes";

type LedgersResponse = { ledgers: string[]; ledger_base: string };

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const msg = typeof body.error === "string" ? body.error : res.statusText;
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
}

export default function Home() {
  const [tab, setTab] = useState<"browse" | "compare">("browse");
  const [ledgerBase, setLedgerBase] = useState<string>("");
  const [ledgers, setLedgers] = useState<string[]>([]);
  const [listError, setListError] = useState<string | null>(null);

  const [selected, setSelected] = useState<string>("");
  const [ledgerData, setLedgerData] = useState<LedgerPayload | null>(null);
  const [ledgerErr, setLedgerErr] = useState<string | null>(null);
  const [ledgerLoading, setLedgerLoading] = useState(false);

  const [left, setLeft] = useState<string>("");
  const [right, setRight] = useState<string>("");
  const [aData, setAData] = useState<LedgerPayload | null>(null);
  const [bData, setBData] = useState<LedgerPayload | null>(null);
  const [cmpErr, setCmpErr] = useState<string | null>(null);
  const [cmpLoading, setCmpLoading] = useState(false);

  const refreshList = useCallback(async () => {
    setListError(null);
    try {
      const data = await fetchJson<LedgersResponse>("/api/ledgers");
      setLedgers(data.ledgers);
      setLedgerBase(data.ledger_base);
      setSelected((cur) => {
        if (cur && data.ledgers.includes(cur)) return cur;
        return data.ledgers[0] ?? "";
      });
      setLeft((cur) => {
        if (cur && data.ledgers.includes(cur)) return cur;
        return data.ledgers[0] ?? "";
      });
      setRight((cur) => {
        if (cur && data.ledgers.includes(cur)) return cur;
        return data.ledgers[1] ?? data.ledgers[0] ?? "";
      });
    } catch (e) {
      setLedgers([]);
      setListError(e instanceof Error ? e.message : "Failed to list ledgers");
    }
  }, []);

  useEffect(() => {
    void refreshList();
  }, [refreshList]);

  useEffect(() => {
    if (!selected) {
      setLedgerData(null);
      return;
    }
    let cancelled = false;
    setLedgerLoading(true);
    setLedgerErr(null);
    void fetchJson<LedgerPayload>(`/api/ledger/${encodeURIComponent(selected)}`)
      .then((d) => {
        if (!cancelled) setLedgerData(d);
      })
      .catch((e: unknown) => {
        if (!cancelled) setLedgerErr(e instanceof Error ? e.message : "Load failed");
      })
      .finally(() => {
        if (!cancelled) setLedgerLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selected]);

  useEffect(() => {
    if (!left || !right || left === right) {
      setAData(null);
      setBData(null);
      return;
    }
    let cancelled = false;
    setCmpLoading(true);
    setCmpErr(null);
    Promise.all([
      fetchJson<LedgerPayload>(`/api/ledger/${encodeURIComponent(left)}`),
      fetchJson<LedgerPayload>(`/api/ledger/${encodeURIComponent(right)}`),
    ])
      .then(([la, lb]) => {
        if (!cancelled) {
          setAData(la);
          setBData(lb);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) setCmpErr(e instanceof Error ? e.message : "Compare failed");
      })
      .finally(() => {
        if (!cancelled) setCmpLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [left, right]);

  const selectCls =
    "mt-1 w-full max-w-md rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900 shadow-sm focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/30 dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100";

  return (
    <div className="min-h-full bg-gradient-to-b from-zinc-100 to-zinc-200/80 dark:from-zinc-950 dark:to-zinc-900">
      <header className="border-b border-zinc-200/80 bg-white/70 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/70">
        <div className="mx-auto flex max-w-6xl flex-col gap-4 px-4 py-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
              Tadvisor ledger
            </h1>
            <p className="mt-1 max-w-xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
              Inspect CSV ledgers written under your ledger directory: book, positions, trades, and
              agent decisions. Compare two portfolios side by side for deltas in cash, equity, and
              holdings.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                tab === "browse"
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                  : "bg-zinc-200/80 text-zinc-800 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
              }`}
              onClick={() => setTab("browse")}
            >
              Browse
            </button>
            <button
              type="button"
              className={`rounded-full px-4 py-2 text-sm font-medium transition ${
                tab === "compare"
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                  : "bg-zinc-200/80 text-zinc-800 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-200 dark:hover:bg-zinc-700"
              }`}
              onClick={() => setTab("compare")}
            >
              Compare
            </button>
            <button
              type="button"
              className="rounded-full border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-800 hover:bg-white dark:border-zinc-600 dark:text-zinc-200 dark:hover:bg-zinc-900"
              onClick={() => void refreshList()}
            >
              Refresh list
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8">
        {ledgerBase ? (
          <p className="mb-6 font-mono text-xs text-zinc-500 dark:text-zinc-500">
            LEDGER_DIR: {ledgerBase}
          </p>
        ) : null}

        {listError ? (
          <div className="mb-6 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-100">
            {listError}
          </div>
        ) : null}

        {!listError && ledgers.length === 0 ? (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-4 text-sm text-amber-950 dark:border-amber-900/40 dark:bg-amber-950/30 dark:text-amber-100">
            No ledgers found (directories with <code className="font-mono">book.csv</code> under
            the ledger root). Run a trade workflow to materialize CSVs, or set{" "}
            <code className="font-mono">LEDGER_DIR</code> when starting{" "}
            <code className="font-mono">npm run dev</code>.
          </div>
        ) : null}

        {tab === "browse" && ledgers.length > 0 ? (
          <div className="space-y-6">
            <label className="block text-sm font-medium text-zinc-700 dark:text-zinc-300">
              Portfolio folder
              <select
                className={selectCls}
                value={selected}
                onChange={(e) => setSelected(e.target.value)}
              >
                {ledgers.map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
              </select>
            </label>

            {ledgerLoading ? (
              <p className="text-sm text-zinc-500">Loading ledger…</p>
            ) : null}
            {ledgerErr ? (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-100">
                {ledgerErr}
              </div>
            ) : null}
            {ledgerData && !ledgerLoading ? <LedgerViewer data={ledgerData} /> : null}
          </div>
        ) : null}

        {tab === "compare" && ledgers.length > 0 ? (
          <div className="space-y-6">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-sm font-medium text-zinc-700 dark:text-zinc-300">
                Ledger A
                <select className={selectCls} value={left} onChange={(e) => setLeft(e.target.value)}>
                  {ledgers.map((id) => (
                    <option key={id} value={id}>
                      {id}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm font-medium text-zinc-700 dark:text-zinc-300">
                Ledger B
                <select
                  className={selectCls}
                  value={right}
                  onChange={(e) => setRight(e.target.value)}
                >
                  {ledgers.map((id) => (
                    <option key={id} value={id}>
                      {id}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {left === right ? (
              <p className="text-sm text-zinc-600 dark:text-zinc-400">
                Pick two different ledgers to see a comparison.
              </p>
            ) : null}

            {cmpLoading ? <p className="text-sm text-zinc-500">Loading comparison…</p> : null}
            {cmpErr ? (
              <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-100">
                {cmpErr}
              </div>
            ) : null}

            {aData && bData && left !== right && !cmpLoading ? (
              <LedgerCompare a={aData} b={bData} />
            ) : null}
          </div>
        ) : null}
      </main>
    </div>
  );
}
