import { NextResponse } from "next/server";

import { getLedgerBaseDir } from "@/lib/ledgerPaths";
import { listLedgerSlugs } from "@/lib/ledgerLoad";

export const dynamic = "force-dynamic";

export async function GET() {
  try {
    const ledgers = await listLedgerSlugs();
    return NextResponse.json({
      ledgers,
      ledger_base: getLedgerBaseDir(),
    });
  } catch (e) {
    const msg = e instanceof Error ? e.message : "Unknown error";
    return NextResponse.json({ error: msg }, { status: 500 });
  }
}
