/**
 * Rendering a route against a stubbed API.
 *
 * `fetch` is stubbed rather than the client mocked, so every test exercises the
 * real query-string assembly, the real error translation and the real cache
 * behaviour. The bodies the stub returns are shaped like the recorded responses
 * under `tests/fixtures/api/`, which is what keeps these tests honest about the
 * contract rather than about a mock.
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { vi } from "vitest";

import { CapabilityProvider } from "@/capabilities/CapabilityContext";
import type {
  AnalysisDetail,
  AnalysisSummary,
  Capabilities,
  Capability,
  Counts,
  FindingRow,
  Page,
  Stats,
} from "@/api/types";

export const EMPTY_COUNTS: Counts = {
  by_verdict: {
    verified_broken: 0,
    likely_stale: 0,
    verified_consistent: 0,
    unverifiable: 0,
  },
  by_severity: { critical: 0, high: 0, medium: 0, low: 0 },
};

export const EMPTY_STATS: Stats = {
  files_scanned: 1,
  files_skipped: 0,
  parse_failures: 0,
  symbols_indexed: 5,
  documents_scanned: 2,
  claims_extracted: 4,
};

export function capability(name: string, available: boolean, detail = "because."): Capability {
  return { name, available, detail };
}

export function capabilities(...items: Capability[]): Capabilities {
  return {
    version: "0.1.0",
    report_schema_version: 1,
    api_version: "1",
    capabilities: items.length
      ? items
      : [
          capability("persistence", true),
          capability("history", true),
          capability("analysis", false, "Set VERITAS_REPOSITORY_ROOT to enable it."),
          capability("revision_comparison", false),
          capability("remediation", false),
          capability("embeddings", false),
        ],
  };
}

export function page<T>(items: T[], overrides: Partial<Page<T>> = {}): Page<T> {
  return {
    items,
    total: items.length,
    limit: 25,
    offset: 0,
    has_more: false,
    ...overrides,
  };
}

export function summary(overrides: Partial<AnalysisSummary> = {}): AnalysisSummary {
  return {
    analysis_id: "run-1",
    target: {
      repository: "acme/widgets",
      head_revision: "WORKTREE",
      base_revision: null,
      is_incremental: false,
      label: "acme/widgets@WORKTREE",
    },
    started_at: "2026-08-05T09:00:00Z",
    finished_at: "2026-08-05T09:00:01Z",
    duration_seconds: 1,
    schema_version: 1,
    stats: EMPTY_STATS,
    counts: EMPTY_COUNTS,
    finding_count: 0,
    diagnostic_count: 0,
    broken_count: 0,
    ...overrides,
  };
}

export function detail(overrides: Partial<AnalysisDetail> = {}): AnalysisDetail {
  return { ...summary(), diagnostics: [], top_findings: [], ...overrides };
}

export function findingRow(overrides: Partial<FindingRow> = {}): FindingRow {
  return {
    id: "run-1:abc123",
    analysis_id: "run-1",
    fingerprint: "abc123",
    rule_id: "V001-signature-mismatch",
    verdict: "verified_broken",
    severity: "high",
    message: "Parameter timeout was renamed to timeout_s.",
    is_actionable: true,
    claim_kind: "parameter_exists",
    subject: "mypkg.client.Client.fetch",
    path: "README.md",
    start_line: 42,
    location_label: "README.md:42",
    evidence_count: 1,
    change_count: 0,
    has_suggested_fix: false,
    ...overrides,
  };
}

/** A request the stub saw, so a test can assert on the query string. */
export interface Recorded {
  url: URL;
  method: string;
}

export interface Stub {
  requests: Recorded[];
  /** Every URL the stub was asked for, path and query. */
  urls: () => string[];
  /** The last request whose path contains `fragment`. */
  last: (fragment: string) => URL | undefined;
}

type Responder = (url: URL) => unknown;
type Routes = Record<string, unknown>;

/**
 * Answer `fetch` from `routes`, keyed by path.
 *
 * A path with no entry answers 404 in the API's own error shape, so a test that
 * forgets a route sees the same failure a browser would.
 */
export function stubApi(routes: Routes): Stub {
  const requests: Recorded[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
      // The client only ever passes a string; the wider signature is `fetch`'s.
      const requested =
        typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
      const url = new URL(requested, "http://dashboard.test");
      requests.push({ url, method: init?.method ?? "GET" });
      // Decoded, because the client percent-encodes a path segment and a
      // finding identifier contains a colon. A stub that matched the raw
      // pathname would be asserting how the client escapes rather than which
      // resource it asked for.
      const pathname = decodeURIComponent(url.pathname);
      const match = Object.keys(routes).find((path) => pathname === path);
      if (match === undefined) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              error: { code: "not_found", message: `No route for ${pathname}`, context: {} },
            }),
            { status: 404, headers: { "content-type": "application/json" } },
          ),
        );
      }
      const entry = routes[match];
      const body = typeof entry === "function" ? (entry as Responder)(url) : entry;
      return Promise.resolve(
        new Response(JSON.stringify(body), {
          status: init?.method === "POST" ? 201 : 200,
          headers: { "content-type": "application/json" },
        }),
      );
    }),
  );
  return {
    requests,
    urls: () => requests.map((item) => `${item.url.pathname}${item.url.search}`),
    last: (fragment) =>
      [...requests].reverse().find((item) => item.url.pathname.includes(fragment))?.url,
  };
}

/** Render `element` at `path`, with a fresh query cache and no retries. */
export function renderRoute(
  element: ReactElement,
  { path = "/", route = "/" }: { path?: string; route?: string } = {},
): RenderResult {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={client}>
      <CapabilityProvider>
        <MemoryRouter initialEntries={[path]}>
          <Routes>
            <Route path={route} element={element} />
          </Routes>
        </MemoryRouter>
      </CapabilityProvider>
    </QueryClientProvider>,
  );
}
