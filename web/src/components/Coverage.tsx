/**
 * The coverage counters, and what could not be inspected.
 *
 * These come before the findings on every Veritas surface, and for the reason
 * the CLI gives: a report with no findings over a repository where three files
 * failed to parse is not a clean bill of health. `parse_failures` is called out
 * rather than sitting in a row of six numbers, because it is the one that
 * changes what the rest of the page means.
 */

import type { Diagnostic, Stats } from "@/api/types";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

const LABELS: Array<[keyof Stats, string]> = [
  ["files_scanned", "files scanned"],
  ["files_skipped", "files skipped"],
  ["parse_failures", "parse failures"],
  ["symbols_indexed", "symbols indexed"],
  ["documents_scanned", "documents scanned"],
  ["claims_extracted", "claims extracted"],
];

export function CoverageStats({ stats }: { stats: Stats }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3">
      {LABELS.map(([key, label]) => (
        <div key={key}>
          <dt className="text-xs text-muted-foreground">{label}</dt>
          <dd
            className={
              key === "parse_failures" && stats.parse_failures > 0
                ? "font-mono text-lg tabular-nums text-broken"
                : "font-mono text-lg tabular-nums"
            }
          >
            {stats[key]}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function Diagnostics({ diagnostics }: { diagnostics: Diagnostic[] }) {
  if (diagnostics.length === 0) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Diagnostics</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">
          Nothing was skipped: every file the analysis listed was read.
        </CardContent>
      </Card>
    );
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>Diagnostics ({diagnostics.length})</CardTitle>
      </CardHeader>
      <CardContent>
        <ul className="space-y-2">
          {diagnostics.map((diagnostic, index) => (
            <li key={`${diagnostic.code}-${index}`} className="flex flex-wrap items-baseline gap-2">
              <Badge tone="stale">{diagnostic.code}</Badge>
              {diagnostic.location && (
                <code className="font-mono text-xs">{diagnostic.location.label}</code>
              )}
              <span className="text-sm">{diagnostic.message}</span>
              {diagnostic.subject && (
                <code className="font-mono text-xs text-muted-foreground">
                  {diagnostic.subject}
                </code>
              )}
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
