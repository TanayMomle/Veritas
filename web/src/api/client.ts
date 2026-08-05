/**
 * The one place this application talks to the API.
 *
 * Two properties are worth stating. Every failure becomes an `ApiError`
 * carrying the server's own `code` and `message`, so a screen can say *why* it
 * cannot show something instead of rendering a generic apology - the API is
 * built to explain itself and this is what keeps that reaching the reader. And
 * every request is relative, so the dashboard is served from wherever it is
 * served from and no base URL is configured anywhere.
 */

import type {
  AnalysisDetail,
  AnalysisSummary,
  Capabilities,
  ErrorBody,
  Finding,
  FindingQuery,
  FindingRow,
  Health,
  Page,
  Repository,
  Statistics,
} from "./types";

export const API_PREFIX = "/api";

/** A failure the API described. `code` is stable; `message` is for a human. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly context: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** Whether this deployment is not configured for what was asked. */
  get isCapabilityUnavailable(): boolean {
    return this.code === "capability_unavailable";
  }

  get isNotFound(): boolean {
    return this.status === 404;
  }
}

type QueryValue = string | number | boolean | undefined | null | string[];

function toSearchParams(query: Record<string, QueryValue>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      // Repeated rather than comma-joined: the API reads a repeated parameter
      // as a union, and a comma is a legal character in a rule id or a path.
      for (const item of value) params.append(key, item);
    } else {
      params.append(key, String(value));
    }
  }
  const rendered = params.toString();
  return rendered ? `?${rendered}` : "";
}

async function request<T>(path: string, query: Record<string, QueryValue> = {}): Promise<T> {
  const response = await fetch(`${API_PREFIX}${path}${toSearchParams(query)}`, {
    headers: { accept: "application/json" },
  });
  if (!response.ok) throw await toError(response);
  return (await response.json()) as T;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${API_PREFIX}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json", accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw await toError(response);
  return (await response.json()) as T;
}

async function toError(response: Response): Promise<ApiError> {
  try {
    const body = (await response.json()) as { error?: ErrorBody };
    if (body.error) {
      return new ApiError(response.status, body.error.code, body.error.message, body.error.context);
    }
  } catch {
    // A non-JSON body means something in front of the API answered - a proxy, a
    // static host. There is nothing to read out of it, so fall through.
  }
  return new ApiError(response.status, "unexpected", `The API returned ${response.status}.`);
}

export const api = {
  capabilities: () => request<Capabilities>("/capabilities"),
  health: () => request<Health>("/health"),
  repositories: () => request<Page<Repository>>("/repositories"),

  analyses: (
    query: {
      repository?: string | undefined;
      limit?: number | undefined;
      offset?: number | undefined;
    } = {},
  ) =>
    request<Page<AnalysisSummary>>("/analyses", query),

  analysis: (analysisId: string) =>
    request<AnalysisDetail>(`/analysis/${encodeURIComponent(analysisId)}`),

  findings: (query: FindingQuery) =>
    request<Page<FindingRow>>("/findings", query as Record<string, QueryValue>),

  finding: (findingId: string) => request<Finding>(`/finding/${encodeURIComponent(findingId)}`),

  statistics: (query: { repository?: string | undefined } = {}) =>
    request<Statistics>("/statistics", query),

  runAnalysis: (repository: string) => post<AnalysisDetail>("/analyses", { repository }),
};
