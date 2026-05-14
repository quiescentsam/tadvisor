import { NextResponse } from "next/server";

import { loadLedgerPayload } from "@/lib/ledgerLoad";
import { assertValidLedgerSlug } from "@/lib/ledgerPaths";

export const dynamic = "force-dynamic";

type RouteContext = { params: Promise<{ slug: string }> };

export async function GET(_req: Request, ctx: RouteContext) {
  const { slug: raw } = await ctx.params;
  try {
    const slug = assertValidLedgerSlug(decodeURIComponent(raw));
    const payload = await loadLedgerPayload(slug);
    if (payload.files_present.length === 0 && !payload.book) {
      return NextResponse.json({ error: "Ledger not found" }, { status: 404 });
    }
    return NextResponse.json(payload);
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Unknown error";
    const status = msg.includes("Invalid") ? 400 : 500;
    return NextResponse.json({ error: msg }, { status });
  }
}
