/**
 * One analysis: what was checked, what was found, and what was not read.
 *
 * The counters and the diagnostics come before the findings, deliberately and
 * for the same reason the CLI prints them first. "Four broken" means one thing
 * over a repository that parsed and another over one where half the files did
 * not, and a reader who scrolls straight to the table should have passed the
 * number that tells them which.
 */

import { useParams } from "react-router-dom";

import { useAnalysis } from "@/api/queries";
import { CoverageStats, Diagnostics } from "@/components/Coverage";
import { FindingsTable } from "@/components/FindingsTable";
import { ErrorState, LoadingRows } from "@/components/States";
import { SeverityCounts, VerdictCounts } from "@/components/Verdicts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";
import { formatDuration, formatInstant, shortRevision } from "@/lib/utils";

export function AnalysisDetail() {
  const { analysisId = "" } = useParams();
  // Error first, then absence. Two guards rather than a status check, because
  // `data` being present is the only condition the rest of this function needs
  // and a reader should not have to reason about which status implies it.
  const { data, error } = useAnalysis(analysisId);

  if (error) return <ErrorState error={error} />;
  if (!data) return <LoadingRows rows={5} />;

  return (
    <div className="space-y-4">
      <header className="space-y-1">
        <h1 className="text-lg font-semibold">{data.target.label}</h1>
        <p className="text-sm text-muted-foreground">
          {formatInstant(data.started_at)} · {formatDuration(data.duration_seconds)} ·{" "}
          <code className="font-mono">{shortRevision(data.target.head_revision)}</code>
        </p>
        {!data.target.is_incremental && (
          <p className="text-xs text-muted-foreground">
            A full scan of one revision. With no base to compare against, the two rules that need
            change evidence abstained, and no finding can name the edit that caused it.
          </p>
        )}
      </header>

      <div className="grid gap-3 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Verdicts</CardTitle>
          </CardHeader>
          <CardContent>
            <VerdictCounts counts={data.counts} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Severity</CardTitle>
          </CardHeader>
          <CardContent>
            <SeverityCounts counts={data.counts} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Coverage</CardTitle>
          </CardHeader>
          <CardContent>
            <CoverageStats stats={data.stats} />
          </CardContent>
        </Card>
      </div>

      <Diagnostics diagnostics={data.diagnostics} />

      <section className="space-y-2">
        <h2 className="text-sm font-semibold">Findings</h2>
        <FindingsTable analysisId={analysisId} />
      </section>
    </div>
  );
}
