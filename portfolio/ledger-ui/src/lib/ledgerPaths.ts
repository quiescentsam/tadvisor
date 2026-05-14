import path from "node:path";

const SLUG_RE = /^[a-zA-Z0-9._-]+$/;

export function getLedgerBaseDir(): string {
  if (process.env.LEDGER_DIR?.trim()) {
    return path.resolve(process.env.LEDGER_DIR.trim());
  }
  return path.resolve(
    /* turbopackIgnore: true */ process.cwd(),
    "..",
    "ledger_data",
  );
}

export function assertValidLedgerSlug(slug: string): string {
  const s = slug.trim();
  if (!s || !SLUG_RE.test(s)) {
    throw new Error("Invalid ledger id");
  }
  if (s.includes("..") || path.isAbsolute(s)) {
    throw new Error("Invalid ledger id");
  }
  return s;
}

export function ledgerDirForSlug(slug: string): string {
  const safe = assertValidLedgerSlug(slug);
  return path.join(getLedgerBaseDir(), safe);
}
