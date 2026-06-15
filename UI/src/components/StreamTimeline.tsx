"use client";

import { JsonTable } from "@/components/JsonTable";
import type { DecideStreamEvent } from "@/lib/types";

type StreamTimelineProps = {
  events: DecideStreamEvent[];
  activeStage: string | null;
};

const stageLabels: Record<string, string> = {
  coordinator: "Coordinator",
  coordinator_reject: "Coordinator reject",
  research_stub: "Research (stub)",
  risk_stub: "Risk (stub)",
  market_researcher: "Market researcher",
  risk_advisor: "Risk advisor",
  senior_trader: "Senior trader",
  senior_stub: "Senior trader (stub)",
  done: "Complete",
  error: "Error",
};

function stageStatus(
  stage: string,
  events: DecideStreamEvent[],
  activeStage: string | null,
): "pending" | "active" | "done" | "error" {
  if (stage === "error") {
    return events.some((e) => e.stage === "error") ? "error" : "pending";
  }
  const hit = events.some((e) => e.stage === stage);
  if (hit) return "done";
  if (activeStage === stage) return "active";
  return "pending";
}

const orderedStages = [
  "coordinator",
  "market_researcher",
  "research_stub",
  "risk_advisor",
  "risk_stub",
  "senior_trader",
  "senior_stub",
  "coordinator_reject",
  "done",
] as const;

export function StreamTimeline({ events, activeStage }: StreamTimelineProps) {
  const visibleStages = orderedStages.filter(
    (stage) =>
      events.some((e) => e.stage === stage) ||
      activeStage === stage ||
      (stage === "done" && events.length > 0),
  );

  if (events.length === 0 && !activeStage) {
    return (
      <div className="rounded-xl border border-dashed border-zinc-300 px-4 py-6 text-center text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
        Chat mode shows each agent stage as events arrive from the streaming API.
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <ol className="space-y-3">
        {visibleStages.map((stage) => {
          const status = stageStatus(stage, events, activeStage);
          const event = events.find((e) => e.stage === stage);
          return (
            <li
              key={stage}
              className="rounded-lg border border-zinc-200 bg-white px-4 py-3 dark:border-zinc-800 dark:bg-zinc-950"
            >
              <div className="mb-3 flex items-center justify-between gap-2">
                <span className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
                  {stageLabels[stage] ?? stage}
                </span>
                <span
                  className={`text-xs font-medium uppercase tracking-wide ${
                    status === "done"
                      ? "text-emerald-600 dark:text-emerald-400"
                      : status === "active"
                        ? "text-sky-600 dark:text-sky-400"
                        : status === "error"
                          ? "text-rose-600 dark:text-rose-400"
                          : "text-zinc-400"
                  }`}
                >
                  {status}
                </span>
              </div>
              {event ? <JsonTable data={event.payload} compact /> : null}
            </li>
          );
        })}
      </ol>

      {events.some((e) => e.stage === "error") ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900 dark:border-rose-900/50 dark:bg-rose-950/40 dark:text-rose-100">
          {String(
            (events.find((e) => e.stage === "error")?.payload as { detail?: string })?.detail ??
              "Stream failed",
          )}
        </div>
      ) : null}
    </div>
  );
}
