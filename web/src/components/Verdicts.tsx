/**
 * How a verdict, a severity and a counter set are shown.
 *
 * Colour carries exactly one meaning here - the verdict - and severity is a
 * separate, uncoloured axis. That is not a style preference: the domain keeps
 * them orthogonal because "is this false" is a question about the code and "how
 * much does it matter" is a question about policy, and a palette that fused them
 * would be the first place the dashboard disagreed with the model.
 */

import type { Counts, Severity, Verdict } from "@/api/types";
import { Badge } from "@/components/ui/primitives";

const VERDICT_TONE: Record<Verdict, "broken" | "stale" | "consistent" | "unverifiable"> = {
  verified_broken: "broken",
  likely_stale: "stale",
  verified_consistent: "consistent",
  unverifiable: "unverifiable",
};

export const VERDICT_LABEL: Record<Verdict, string> = {
  verified_broken: "verified broken",
  likely_stale: "likely stale",
  verified_consistent: "verified consistent",
  unverifiable: "unverifiable",
};

/** The order every Veritas surface lists verdicts in: most certain first. */
export const VERDICT_ORDER: Verdict[] = [
  "verified_broken",
  "likely_stale",
  "unverifiable",
  "verified_consistent",
];

export const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low"];

export function VerdictBadge({ verdict }: { verdict: Verdict }) {
  return <Badge tone={VERDICT_TONE[verdict]}>{VERDICT_LABEL[verdict]}</Badge>;
}

export function SeverityBadge({ severity }: { severity: Severity }) {
  return <Badge tone="neutral">{severity}</Badge>;
}

/**
 * The counters, always all four.
 *
 * Never filtered to the non-zero ones. "Zero findings" means nothing without the
 * denominator - it could mean the documentation is honest, or that one file
 * parsed - which is why the CLI prints every verdict count too.
 */
export function VerdictCounts({ counts }: { counts: Counts }) {
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-2">
      {VERDICT_ORDER.map((verdict) => (
        <div key={verdict} className="min-w-24">
          <dt className="text-xs text-muted-foreground">{VERDICT_LABEL[verdict]}</dt>
          <dd className="font-mono text-lg tabular-nums">{counts.by_verdict[verdict] ?? 0}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SeverityCounts({ counts }: { counts: Counts }) {
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-2">
      {SEVERITY_ORDER.map((severity) => (
        <div key={severity} className="min-w-20">
          <dt className="text-xs text-muted-foreground">{severity}</dt>
          <dd className="font-mono text-lg tabular-nums">{counts.by_severity[severity] ?? 0}</dd>
        </div>
      ))}
    </dl>
  );
}
