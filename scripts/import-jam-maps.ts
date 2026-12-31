import { readFileSync } from "node:fs";
import { db, closeDb } from "../db/client";
import type { AppDb } from "../db/schema";
import { runJamMapImport } from "../lib/jam-maps/run";
import { announceTarget } from "./target";
import { databaseUrl } from "../db/url";

/**
 * Loads measured jam maps (docs/ear/CONTRACT.md) into `jam_maps`.
 *
 * `.env` may point at production. Trust the target line printed below.
 *
 * Usage:
 *   npm run import-jam-maps -- <file.jsonl> --dry-run
 *   npm run import-jam-maps -- <file.jsonl>
 *
 * Lines that break the contract are listed and left out, and the exit code is
 * 1 when there were any. The site shows new maps once its cache drops (nightly,
 * or within the hour).
 */
const args = process.argv.slice(2);
const dryRun = args.includes("--dry-run");
const file = args.find((a) => !a.startsWith("--"));
if (!file) {
  console.error("usage: npm run import-jam-maps -- <file.jsonl> [--dry-run]");
  process.exit(1);
}
announceTarget(databaseUrl() ?? "", { readOnly: dryRun });

async function main(path: string) {
  const summary = await runJamMapImport({ db: db as unknown as AppDb, jsonl: readFileSync(path, "utf8"), dryRun });
  console.log(
    `${dryRun ? "[dry-run] " : ""}read=${summary.read} stored=${summary.stored} rejected=${summary.rejected.length}`,
  );
  for (const r of summary.rejected.slice(0, 40)) console.log(`  line ${r.line}: ${r.reason}`);
  if (summary.rejected.length > 40) console.log(`  … and ${summary.rejected.length - 40} more`);
  await closeDb();
  if (summary.rejected.length > 0) process.exitCode = 1;
}

main(file).catch(async (e) => { console.error(e); await closeDb(); process.exit(1); });
