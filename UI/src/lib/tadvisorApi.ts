import type {
  DecideStreamEvent,
  FinalTradingDecision,
  PortfolioRequest,
} from "@/lib/types";

const DEFAULT_BASE = "http://127.0.0.1:8000";

export function getApiBaseUrl(): string {
  const fromEnv = process.env.NEXT_PUBLIC_TADVISOR_API_URL?.trim();
  return fromEnv || DEFAULT_BASE;
}

async function readErrorDetail(res: Response): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: string | unknown[] };
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) return JSON.stringify(body.detail);
  } catch {
    /* ignore */
  }
  return res.statusText || `HTTP ${res.status}`;
}

export async function checkHealth(baseUrl = getApiBaseUrl()): Promise<boolean> {
  try {
    const res = await fetch(`${baseUrl}/health`, { cache: "no-store" });
    if (!res.ok) return false;
    const body = (await res.json()) as { status?: string };
    return body.status === "ok";
  } catch {
    return false;
  }
}

export async function postDecide(
  body: PortfolioRequest,
  baseUrl = getApiBaseUrl(),
): Promise<FinalTradingDecision> {
  const res = await fetch(`${baseUrl}/decide`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readErrorDetail(res));
  }
  return (await res.json()) as FinalTradingDecision;
}

export async function* streamDecide(
  body: PortfolioRequest,
  baseUrl = getApiBaseUrl(),
  signal?: AbortSignal,
): AsyncGenerator<DecideStreamEvent> {
  const res = await fetch(`${baseUrl}/decide/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) {
    throw new Error(await readErrorDetail(res));
  }
  if (!res.body) {
    throw new Error("Streaming response has no body");
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed) continue;
        yield JSON.parse(trimmed) as DecideStreamEvent;
      }
    }

    const tail = buffer.trim();
    if (tail) {
      yield JSON.parse(tail) as DecideStreamEvent;
    }
  } finally {
    reader.releaseLock();
  }
}
