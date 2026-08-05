/**
 * The findings explorer: search, filter, sort, page.
 *
 * **Every one of those happens on the server.** TanStack Table renders and
 * nothing else - no client-side filter model, no client-side sort - because a
 * table that filtered the fifty rows it happens to hold would quietly disagree
 * with the count beside it, and a reader who searches for a finding they know
 * exists and does not find it has learned the tool is unreliable.
 *
 * The sort keys, the search fields and the ordering are all `veritas.api.queries`
 * decisions. This component turns clicks into query parameters.
 */

import {
  flexRender,
  getCoreRowModel,
  useReactTable,
  type ColumnDef,
} from "@tanstack/react-table";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { useFindings } from "@/api/queries";
import type { FindingRow, Severity, SortDirection, SortField, Verdict } from "@/api/types";
import { EmptyState, ErrorState, LoadingRows } from "@/components/States";
import { SEVERITY_ORDER, SeverityBadge, VERDICT_LABEL, VERDICT_ORDER, VerdictBadge } from "@/components/Verdicts";
import {
  Badge,
  Button,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/primitives";

const PAGE_SIZE = 25;

/** Which column header maps to which server-side sort field. */
const SORTABLE: Partial<Record<string, SortField>> = {
  severity: "severity",
  verdict: "verdict",
  rule_id: "rule_id",
  location: "path",
  subject: "subject",
};

function columns(): ColumnDef<FindingRow>[] {
  return [
    {
      id: "severity",
      header: "Severity",
      cell: ({ row }) => <SeverityBadge severity={row.original.severity} />,
    },
    {
      id: "verdict",
      header: "Verdict",
      cell: ({ row }) => <VerdictBadge verdict={row.original.verdict} />,
    },
    {
      id: "rule_id",
      header: "Rule",
      cell: ({ row }) => <code className="font-mono text-xs">{row.original.rule_id}</code>,
    },
    {
      id: "message",
      header: "Finding",
      cell: ({ row }) => (
        <Link className="underline-offset-2 hover:underline" to={`/findings/${row.original.id}`}>
          {row.original.message}
        </Link>
      ),
    },
    {
      id: "subject",
      header: "Subject",
      cell: ({ row }) => (
        <code className="font-mono text-xs text-muted-foreground">{row.original.subject}</code>
      ),
    },
    {
      id: "location",
      header: "Location",
      cell: ({ row }) => (
        <code className="font-mono text-xs whitespace-nowrap">{row.original.location_label}</code>
      ),
    },
    {
      id: "evidence",
      header: "Evidence",
      cell: ({ row }) =>
        row.original.evidence_count > 0 ? (
          <Badge tone="neutral">{row.original.evidence_count}</Badge>
        ) : (
          <span className="text-xs text-muted-foreground">—</span>
        ),
    },
  ];
}

export function FindingsTable({ analysisId }: { analysisId: string }) {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [verdicts, setVerdicts] = useState<Verdict[]>([]);
  const [severities, setSeverities] = useState<Severity[]>([]);
  const [sort, setSort] = useState<SortField>("default");
  const [direction, setDirection] = useState<SortDirection>("asc");
  const [offset, setOffset] = useState(0);

  // Typing should not be one request per keystroke, and it should not be a
  // stale table either. 250ms is short enough that the result feels like the
  // search box and long enough that a word is one request.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQuery(search);
      setOffset(0);
    }, 250);
    return () => clearTimeout(timer);
  }, [search]);

  const { data, isPending, error, isPlaceholderData } = useFindings({
    analysis_id: analysisId,
    q: query,
    verdict: verdicts,
    severity: severities,
    sort,
    direction,
    limit: PAGE_SIZE,
    offset,
  });

  const table = useReactTable({
    data: data?.items ?? [],
    columns: columns(),
    getCoreRowModel: getCoreRowModel(),
    manualSorting: true,
    manualFiltering: true,
    manualPagination: true,
  });

  function toggleSort(columnId: string) {
    const field = SORTABLE[columnId];
    if (!field) return;
    if (sort === field) {
      setDirection(direction === "asc" ? "desc" : "asc");
    } else {
      setSort(field);
      setDirection("asc");
    }
    setOffset(0);
  }

  function toggle<T>(values: T[], value: T, set: (next: T[]) => void) {
    set(values.includes(value) ? values.filter((item) => item !== value) : [...values, value]);
    setOffset(0);
  }

  if (error) return <ErrorState error={error} />;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          className="max-w-xs"
          type="search"
          aria-label="Search findings"
          placeholder="Search message, rule, subject, path, evidence…"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        {(verdicts.length > 0 || severities.length > 0 || query !== "") && (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setSearch("");
              setVerdicts([]);
              setSeverities([]);
              setOffset(0);
            }}
          >
            Clear filters
          </Button>
        )}
      </div>

      <div className="flex flex-wrap gap-4">
        <FilterGroup label="Verdict">
          {VERDICT_ORDER.map((verdict) => (
            <FilterToggle
              key={verdict}
              label={VERDICT_LABEL[verdict]}
              pressed={verdicts.includes(verdict)}
              onClick={() => toggle(verdicts, verdict, setVerdicts)}
            />
          ))}
        </FilterGroup>
        <FilterGroup label="Severity">
          {SEVERITY_ORDER.map((severity) => (
            <FilterToggle
              key={severity}
              label={severity}
              pressed={severities.includes(severity)}
              onClick={() => toggle(severities, severity, setSeverities)}
            />
          ))}
        </FilterGroup>
      </div>

      {isPending ? (
        <LoadingRows rows={6} />
      ) : data && data.total === 0 ? (
        <EmptyState
          title="No findings match"
          detail={
            query || verdicts.length || severities.length
              ? "Every finding in this analysis was filtered out. Clear the filters to see them."
              : "This analysis produced no findings at all. Check the coverage counters above before reading that as good news."
          }
        />
      ) : (
        <div
          className={isPlaceholderData ? "rounded-lg border opacity-60" : "rounded-lg border"}
          aria-busy={isPlaceholderData}
        >
          <Table>
            <TableHeader>
              {table.getHeaderGroups().map((group) => (
                <TableRow key={group.id}>
                  {group.headers.map((header) => {
                    const field = SORTABLE[header.column.id];
                    const active = field !== undefined && field === sort;
                    return (
                      <TableHead key={header.id} aria-sort={ariaSort(active, direction)}>
                        {field ? (
                          <button
                            type="button"
                            className="inline-flex items-center gap-1 hover:text-foreground"
                            onClick={() => toggleSort(header.column.id)}
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            <span aria-hidden="true">
                              {active ? (direction === "asc" ? "↑" : "↓") : ""}
                            </span>
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </TableHead>
                    );
                  })}
                </TableRow>
              ))}
            </TableHeader>
            <TableBody>
              {table.getRowModel().rows.map((row) => (
                <TableRow key={row.id}>
                  {row.getVisibleCells().map((cell) => (
                    <TableCell key={cell.id}>
                      {flexRender(cell.column.columnDef.cell, cell.getContext())}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {data && data.total > 0 && (
        <Pagination
          total={data.total}
          offset={data.offset}
          shown={data.items.length}
          hasMore={data.has_more}
          onPrevious={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
          onNext={() => setOffset(offset + PAGE_SIZE)}
        />
      )}
    </div>
  );
}

function ariaSort(active: boolean, direction: SortDirection): "ascending" | "descending" | "none" {
  if (!active) return "none";
  return direction === "asc" ? "ascending" : "descending";
}

function FilterGroup({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <fieldset className="flex flex-wrap items-center gap-1">
      <legend className="sr-only">{label}</legend>
      <span className="mr-1 text-xs text-muted-foreground">{label}</span>
      {children}
    </fieldset>
  );
}

function FilterToggle({
  label,
  pressed,
  onClick,
}: {
  label: string;
  pressed: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={
        pressed
          ? "rounded-md border border-foreground bg-foreground px-2 py-0.5 text-xs text-background"
          : "rounded-md border border-input px-2 py-0.5 text-xs hover:bg-accent"
      }
    >
      {label}
    </button>
  );
}

export function Pagination({
  total,
  offset,
  shown,
  hasMore,
  onPrevious,
  onNext,
}: {
  total: number;
  offset: number;
  shown: number;
  hasMore: boolean;
  onPrevious: () => void;
  onNext: () => void;
}) {
  return (
    <div className="flex items-center justify-between text-sm">
      <p className="text-muted-foreground" role="status">
        {shown === 0 ? "No rows" : `${offset + 1}–${offset + shown} of ${total}`}
      </p>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" disabled={offset === 0} onClick={onPrevious}>
          Previous
        </Button>
        <Button variant="outline" size="sm" disabled={!hasMore} onClick={onNext}>
          Next
        </Button>
      </div>
    </div>
  );
}
