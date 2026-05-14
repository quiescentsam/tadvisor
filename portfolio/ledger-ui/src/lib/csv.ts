import { parse } from "csv-parse/sync";

export function parseCsv(text: string): Record<string, string>[] {
  const trimmed = text.trim();
  if (!trimmed) return [];
  return parse(trimmed, {
    columns: true,
    skip_empty_lines: true,
    relax_quotes: false,
    trim: true,
  }) as Record<string, string>[];
}
