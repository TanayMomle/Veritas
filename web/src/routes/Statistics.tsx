/**
 * What a repository's stored analyses add up to.
 *
 * Every number here is a count of findings the engine decided, and each one is
 * a link back to the findings it counts. Nothing on this page is a score or a
 * grade: a number a reader cannot trace to a list of findings would be the first
 * thing in Veritas that cannot be defended.
 *
 * The trend is drawn as bars rather than a chart library - two dependencies and
 * a canvas for a series of integers is not a trade this project makes.
 */

import { Link, useParams } from "react-router-dom";

import { useStatistics } from "@/api/queries";
import type { Breakdown, TrendPoint } from "@/api/types";
import { CoverageStats } from "@/components/Coverage";
import { EmptyState, ErrorState, LoadingRows } from "@/components/States";
import { VerdictCounts } from "@/components/Verdicts";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/primitives";
import { formatInstant } from "@/lib/utils";

export function Statistics() {
  const { repository = "" } = useParams();
  const { data, error } = useStatistics(repository);

  if (error) return <ErrorState error={error} />;
  if (!data) return <LoadingRows rows={4} />;
  if (data.analysis_count === 0) {
    return (
      <EmptyState
        title="Nothing to add up"
        detail={`No analyses are stored for ${repository}.`}
      />
    );
  }

  return (
    <div className="space-y-4">
      <header>
        <h1 className="text-lg font-semibold">{repository}</h1>
        <p className="text-sm text-muted-foreground">
          Over {data.analysis_count} stored {data.analysis_count === 1 ? "analysis" : "analyses"}.
        </p>
      </header>

      <div className="grid gap-3 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Latest analysis</CardTitle>
            <CardDescription>
              {data.latest_analysis_id && (
                <Link
                  className="underline-offset-2 hover:underline"
                  to={`/analyses/${data.latest_analysis_id}`}
                >
                  Open it
                </Link>
              )}
            </CardDescription>
          </CardHeader>
          <CardContent>
            <VerdictCounts counts={data.totals} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Coverage of the latest analysis</CardTitle>
          </CardHeader>
          <CardContent>
            <CoverageStats stats={data.coverage} />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Proven breaks over time</CardTitle>
          <CardDescription>
            One bar per stored analysis, oldest first. Height is the count of findings the symbol
            table proved false.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Trend points={data.trend} />
        </CardContent>
      </Card>

      <div className="grid gap-3 lg:grid-cols-2">
        <BreakdownCard
          title="By rule"
          description="The latest analysis only — a finding that survives a push exists in every analysis since, and summing them would count one stale sentence many times."
          rows={data.by_rule}
        />
        <BreakdownCard
          title="By file"
          description="The latest analysis only, for the same reason."
          rows={data.by_path}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>What could not be inspected</CardTitle>
          <CardDescription>Diagnostics of the latest analysis, by reason.</CardDescription>
        </CardHeader>
        <CardContent>
          {Object.keys(data.diagnostic_codes).length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Nothing. Every file the analysis listed was read.
            </p>
          ) : (
            <dl className="flex flex-wrap gap-x-8 gap-y-2">
              {Object.entries(data.diagnostic_codes).map(([code, count]) => (
                <div key={code}>
                  <dt className="text-xs text-muted-foreground">{code}</dt>
                  <dd className="font-mono text-lg tabular-nums">{count}</dd>
                </div>
              ))}
            </dl>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function Trend({ points }: { points: TrendPoint[] }) {
  const peak = Math.max(1, ...points.map((point) => point.broken_count));
  return (
    <ol className="flex h-32 items-end gap-1" aria-label="Proven breaks per analysis">
      {points.map((point) => (
        <li key={point.analysis_id} className="flex h-full flex-1 flex-col justify-end">
          <Link
            to={`/analyses/${point.analysis_id}`}
            title={`${formatInstant(point.started_at)} — ${point.broken_count} broken`}
            aria-label={`${formatInstant(point.started_at)}: ${point.broken_count} broken`}
            className="block w-full rounded-t bg-broken/70 hover:bg-broken"
            style={{
              height: `${Math.max(2, (point.broken_count / peak) * 100)}%`,
            }}
          />
        </li>
      ))}
    </ol>
  );
}

function BreakdownCard({
  title,
  description,
  rows,
}: {
  title: string;
  description: string;
  rows: Breakdown[];
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {rows.length === 0 ? (
          <p className="text-sm text-muted-foreground">No findings to break down.</p>
        ) : (
          <ul className="space-y-1">
            {rows.map((row) => (
              <li key={row.key} className="flex items-baseline justify-between gap-4 text-sm">
                <code className="truncate font-mono text-xs">{row.key}</code>
                <span className="shrink-0 font-mono tabular-nums">
                  {row.total}
                  {row.broken > 0 && <span className="text-broken"> ({row.broken} broken)</span>}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
