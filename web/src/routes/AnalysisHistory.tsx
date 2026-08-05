/**
 * One repository's analyses, newest first.
 *
 * Gated on the `history` capability. Without a durable store the API still
 * answers - the session's own analyses are there - but "history" would be a
 * misleading word for it, so the reason is shown instead of a list that looks
 * short for no visible cause.
 */

import { Link, useParams } from "react-router-dom";
import { useState } from "react";

import { useAnalyses } from "@/api/queries";
import type { AnalysisSummary } from "@/api/types";
import { CAPABILITY } from "@/capabilities/CapabilityContext";
import { Pagination } from "@/components/FindingsTable";
import { CapabilityGate, EmptyState, ErrorState, LoadingRows } from "@/components/States";
import { VERDICT_ORDER, VERDICT_LABEL } from "@/components/Verdicts";
import {
  Button,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/primitives";
import { formatDuration, formatInstant, shortRevision } from "@/lib/utils";

const PAGE_SIZE = 20;

export function AnalysisHistory() {
  const { repository = "" } = useParams();
  const [offset, setOffset] = useState(0);
  const { data, error } = useAnalyses(repository, PAGE_SIZE, offset);

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold">{repository}</h1>
          <p className="text-sm text-muted-foreground">Every stored analysis, newest first.</p>
        </div>
        <Button asChild variant="outline" size="sm">
          <Link to={`/repositories/${encodeURIComponent(repository)}/statistics`}>Statistics</Link>
        </Button>
      </header>

      <CapabilityGate capability={CAPABILITY.history} title="History is not kept here">
        {error ? (
          <ErrorState error={error} />
        ) : !data ? (
          <LoadingRows rows={5} />
        ) : data.items.length === 0 ? (
          <EmptyState
            title="No analyses stored"
            detail={`Nothing has been analysed for ${repository}.`}
          />
        ) : (
          <div className="space-y-3">
            <HistoryTable analyses={data.items} />
            <Pagination
              total={data.total}
              offset={data.offset}
              shown={data.items.length}
              hasMore={data.has_more}
              onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              onNext={() => setOffset(offset + PAGE_SIZE)}
            />
          </div>
        )}
      </CapabilityGate>
    </div>
  );
}

function HistoryTable({ analyses }: { analyses: AnalysisSummary[] }) {
  return (
    <div className="rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Started</TableHead>
            <TableHead>Revision</TableHead>
            {VERDICT_ORDER.map((verdict) => (
              <TableHead key={verdict}>{VERDICT_LABEL[verdict]}</TableHead>
            ))}
            <TableHead>Coverage</TableHead>
            <TableHead>Took</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {analyses.map((analysis) => (
            <TableRow key={analysis.analysis_id}>
              <TableCell>
                <Link
                  className="underline-offset-2 hover:underline"
                  to={`/analyses/${analysis.analysis_id}`}
                >
                  {formatInstant(analysis.started_at)}
                </Link>
              </TableCell>
              <TableCell>
                <code className="font-mono text-xs">
                  {shortRevision(analysis.target.head_revision)}
                  {analysis.target.is_incremental && (
                    <span className="text-muted-foreground">
                      {" ← "}
                      {shortRevision(analysis.target.base_revision)}
                    </span>
                  )}
                </code>
              </TableCell>
              {VERDICT_ORDER.map((verdict) => (
                <TableCell key={verdict} className="font-mono tabular-nums">
                  {analysis.counts.by_verdict[verdict] ?? 0}
                </TableCell>
              ))}
              <TableCell className="text-xs text-muted-foreground">
                {analysis.stats.files_scanned} files, {analysis.stats.claims_extracted} claims
                {analysis.stats.parse_failures > 0 && (
                  <span className="text-broken">
                    {" · "}
                    {analysis.stats.parse_failures} unparsed
                  </span>
                )}
              </TableCell>
              <TableCell className="font-mono text-xs tabular-nums">
                {formatDuration(analysis.duration_seconds)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
