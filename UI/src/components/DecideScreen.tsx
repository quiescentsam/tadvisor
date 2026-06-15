"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { DecisionResult } from "@/components/DecisionResult";
import { PortfolioForm } from "@/components/PortfolioForm";
import { StreamTimeline } from "@/components/StreamTimeline";
import { checkHealth, getApiBaseUrl, postDecide, streamDecide } from "@/lib/tadvisorApi";
import type { DecideStreamEvent, FinalTradingDecision, PortfolioRequest } from "@/lib/types";
import { DEFAULT_PORTFOLIO } from "@/lib/types";

type RunMode = "decision" | "chat";

function extractFinal(events: DecideStreamEvent[]): FinalTradingDecision | null {
  const done = events.find((e) => e.stage === "done");
  if (done?.payload?.final && typeof done.payload.final === "object") {
    return done.payload.final as FinalTradingDecision;
  }
  const senior = events.find((e) => e.stage === "senior_trader");
  if (senior?.payload?.final && typeof senior.payload.final === "object") {
    return senior.payload.final as FinalTradingDecision;
  }
  return null;
}

export function DecideScreen() {
  const [apiBase] = useState(getApiBaseUrl);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [portfolio, setPortfolio] = useState<PortfolioRequest>(DEFAULT_PORTFOLIO);
  const [mode, setMode] = useState<RunMode>("decision");
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [decision, setDecision] = useState<FinalTradingDecision | null>(null);
  const [streamEvents, setStreamEvents] = useState<DecideStreamEvent[]>([]);
  const [activeStage, setActiveStage] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const refreshHealth = useCallback(async () => {
    setApiOnline(await checkHealth(apiBase));
  }, [apiBase]);

  useEffect(() => {
    void refreshHealth();
    const id = window.setInterval(() => void refreshHealth(), 15_000);
    return () => window.clearInterval(id);
  }, [refreshHealth]);

  const resetRun = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setError(null);
    setDecision(null);
    setStreamEvents([]);
    setActiveStage(null);
  };

  const run = async () => {
    resetRun();
    setRunning(true);

    const body: PortfolioRequest = {
      ...portfolio,
      symbol: portfolio.symbol.trim().toUpperCase(),
    };

    try {
      if (mode === "decision") {
        const result = await postDecide(body, apiBase);
        setDecision(result);
      } else {
        const controller = new AbortController();
        abortRef.current = controller;
        const events: DecideStreamEvent[] = [];

        for await (const event of streamDecide(body, apiBase, controller.signal)) {
          if (event.stage === "error") {
            events.push(event);
            setStreamEvents([...events]);
            throw new Error(String((event.payload as { detail?: string }).detail ?? "Stream error"));
          }
          setActiveStage(event.stage);
          events.push(event);
          setStreamEvents([...events]);
        }

        setActiveStage(null);
        setDecision(extractFinal(events));
      }
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setRunning(false);
      setActiveStage(null);
      abortRef.current = null;
    }
  };

  const cancel = () => {
    abortRef.current?.abort();
    setRunning(false);
    setActiveStage(null);
  };

  return (
    <div className="min-h-full bg-gradient-to-b from-zinc-100 to-zinc-200/80 dark:from-zinc-950 dark:to-zinc-900">
      <header className="border-b border-zinc-200/80 bg-white/70 backdrop-blur dark:border-zinc-800 dark:bg-zinc-950/70">
        <div className="mx-auto flex max-w-5xl flex-col gap-4 px-4 py-6 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
              TAdvisor Decide
            </h1>
            <p className="mt-1 max-w-xl text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">
              Submit portfolio state to the TAdvisor API in{" "}
              <strong className="font-medium text-zinc-700 dark:text-zinc-300">Decision mode</strong>{" "}
              or{" "}
              <strong className="font-medium text-zinc-700 dark:text-zinc-300">Chat mode</strong>{" "}
              — no CLI.
            </p>
          </div>
          <div className="flex items-center gap-2 text-sm">
            <span
              className={`inline-flex h-2.5 w-2.5 rounded-full ${
                apiOnline === null
                  ? "bg-zinc-400"
                  : apiOnline
                    ? "bg-emerald-500"
                    : "bg-rose-500"
              }`}
              aria-hidden
            />
            <span className="text-zinc-600 dark:text-zinc-400">
              API {apiOnline ? "online" : apiOnline === false ? "offline" : "checking…"}
            </span>
            <button
              type="button"
              className="rounded-full border border-zinc-300 px-3 py-1 text-xs font-medium text-zinc-700 hover:bg-white dark:border-zinc-600 dark:text-zinc-200 dark:hover:bg-zinc-900"
              onClick={() => void refreshHealth()}
            >
              Retry
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-8 px-4 py-8">
        <p className="font-mono text-xs text-zinc-500 dark:text-zinc-500">
          NEXT_PUBLIC_TADVISOR_API_URL: {apiBase}
        </p>

        {apiOnline === false ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-950 dark:border-amber-900/40 dark:bg-amber-950/30 dark:text-amber-100">
            Start the API from the repo root:{" "}
            <code className="font-mono">MOCK_LLM=true uvicorn api:app --host 127.0.0.1 --port 8000</code>
          </div>
        ) : null}

        <section className="rounded-xl border border-zinc-200 bg-white p-5 shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            Portfolio state
          </h2>
          <div className="mt-4">
            <PortfolioForm value={portfolio} onChange={setPortfolio} disabled={running} />
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-3 border-t border-zinc-100 pt-5 dark:border-zinc-800">
            <span className="text-sm font-medium text-zinc-700 dark:text-zinc-300">Mode</span>
            <div className="inline-flex rounded-full bg-zinc-100 p-1 dark:bg-zinc-900">
              <button
                type="button"
                disabled={running}
                className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
                  mode === "decision"
                    ? "bg-white text-zinc-900 shadow dark:bg-zinc-800 dark:text-zinc-100"
                    : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                }`}
                onClick={() => setMode("decision")}
              >
                Decision mode
              </button>
              <button
                type="button"
                disabled={running}
                className={`rounded-full px-4 py-1.5 text-sm font-medium transition ${
                  mode === "chat"
                    ? "bg-white text-zinc-900 shadow dark:bg-zinc-800 dark:text-zinc-100"
                    : "text-zinc-600 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-200"
                }`}
                onClick={() => setMode("chat")}
              >
                Chat mode
              </button>
            </div>

            <button
              type="button"
              disabled={running || !portfolio.symbol.trim()}
              className="rounded-full bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
              onClick={() => void run()}
            >
              {running ? "Running…" : "Run decision"}
            </button>

            {running && mode === "chat" ? (
              <button
                type="button"
                className="rounded-full border border-zinc-300 px-4 py-2 text-sm font-medium text-zinc-700 hover:bg-zinc-50 dark:border-zinc-600 dark:text-zinc-200 dark:hover:bg-zinc-900"
                onClick={cancel}
              >
                Cancel
              </button>
            ) : null}
          </div>
        </section>

        {error ? (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-100">
            {error}
          </div>
        ) : null}

        <div className="grid gap-8 lg:grid-cols-2">
          <section>
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-zinc-500">
              Final decision
            </h2>
            <DecisionResult decision={decision} />
          </section>

          {mode === "chat" ? (
            <section>
              <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-zinc-500">
                Chat timeline
              </h2>
              <StreamTimeline events={streamEvents} activeStage={activeStage} />
            </section>
          ) : null}
        </div>
      </main>
    </div>
  );
}
