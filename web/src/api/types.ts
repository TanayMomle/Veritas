/**
 * The wire contract, restated in TypeScript.
 *
 * Hand-written rather than generated, and deliberately so at this size: a
 * generator would add a build step and a checked-in artefact to keep in sync,
 * for a surface of eight endpoints. The cost is that these can drift from
 * `veritas/api/schemas/`, and what catches that is the recorded responses under
 * `tests/fixtures/api/` - the same documents these types describe.
 *
 * Every field here is one attribute of a model the analysis engine already
 * decided. Nothing in this application computes a verdict, a severity, a count
 * or an ordering.
 */

export type Verdict = "verified_broken" | "likely_stale" | "verified_consistent" | "unverifiable";

export type Severity = "critical" | "high" | "medium" | "low";

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
}

export interface ErrorBody {
  code: string;
  message: string;
  context: Record<string, unknown>;
}

export interface Location {
  path: string;
  start_line: number;
  end_line: number;
  start_column: number | null;
  end_column: number | null;
  label: string;
}

export interface Capability {
  name: string;
  available: boolean;
  detail: string;
}

export interface Capabilities {
  version: string;
  report_schema_version: number;
  api_version: string;
  capabilities: Capability[];
}

export interface Health extends Capabilities {
  status: string;
}

export interface Target {
  repository: string;
  head_revision: string | null;
  base_revision: string | null;
  is_incremental: boolean;
  label: string;
}

export interface Stats {
  files_scanned: number;
  files_skipped: number;
  parse_failures: number;
  symbols_indexed: number;
  documents_scanned: number;
  claims_extracted: number;
}

export interface Counts {
  by_verdict: Record<string, number>;
  by_severity: Record<string, number>;
}

export interface Diagnostic {
  code: string;
  message: string;
  subject: string | null;
  location: Location | null;
}

export interface AnalysisSummary {
  analysis_id: string;
  target: Target;
  started_at: string;
  finished_at: string;
  duration_seconds: number;
  schema_version: number;
  stats: Stats;
  counts: Counts;
  finding_count: number;
  diagnostic_count: number;
  broken_count: number;
}

export interface AnalysisDetail extends AnalysisSummary {
  diagnostics: Diagnostic[];
  top_findings: FindingRow[];
}

export interface Repository {
  repository: string;
  analysis_count: number;
  latest: AnalysisSummary;
}

export interface FindingRow {
  id: string;
  analysis_id: string;
  fingerprint: string;
  rule_id: string;
  verdict: Verdict;
  severity: Severity;
  message: string;
  is_actionable: boolean;
  claim_kind: string;
  subject: string;
  path: string;
  start_line: number;
  location_label: string;
  evidence_count: number;
  change_count: number;
  has_suggested_fix: boolean;
}

export interface Parameter {
  name: string;
  kind: string;
  position: number;
  annotation: string | null;
  default: string | null;
}

export interface Signature {
  parameters: Parameter[];
  return_annotation: string | null;
  is_async: boolean;
  rendered: string;
}

export interface Claim {
  kind: string;
  subject: string;
  target: string | null;
  asserted_value: string | null;
  asserted_signature: Signature | null;
  raw_text: string;
  confidence: number;
  is_deterministic: boolean;
  location: Location;
  describes: string;
}

export interface Evidence {
  summary: string;
  expected: string | null;
  actual: string | null;
  location: Location;
  describes: string;
}

export interface Change {
  kind: string;
  qualified_name: string;
  target: string | null;
  before: string | null;
  after: string | null;
  previous_qualified_name: string | null;
  is_breaking: boolean;
  location: Location | null;
  describes: string;
}

export interface SuggestedFix {
  original: string;
  replacement: string;
  rationale: string;
  location: Location;
}

export interface Finding {
  id: string;
  analysis_id: string;
  fingerprint: string;
  rule_id: string;
  verdict: Verdict;
  severity: Severity;
  message: string;
  is_actionable: boolean;
  claim: Claim;
  evidence: Evidence[];
  changes: Change[];
  suggested_fix: SuggestedFix | null;
}

export interface Breakdown {
  key: string;
  total: number;
  broken: number;
  actionable: number;
}

export interface TrendPoint {
  analysis_id: string;
  started_at: string;
  head_revision: string | null;
  counts: Counts;
  stats: Stats;
  finding_count: number;
  diagnostic_count: number;
  broken_count: number;
}

export interface Statistics {
  repository: string | null;
  analysis_count: number;
  latest_analysis_id: string | null;
  totals: Counts;
  coverage: Stats;
  by_rule: Breakdown[];
  by_path: Breakdown[];
  trend: TrendPoint[];
  diagnostic_codes: Record<string, number>;
}

/** What a findings table may be ordered by. Mirrors `veritas.api.queries`. */
export type SortField = "default" | "severity" | "verdict" | "rule_id" | "path" | "subject";

export type SortDirection = "asc" | "desc";

export interface FindingQuery {
  analysis_id?: string;
  repository?: string;
  q?: string;
  verdict?: Verdict[];
  severity?: Severity[];
  rule_id?: string[];
  path_prefix?: string;
  actionable_only?: boolean;
  sort?: SortField;
  direction?: SortDirection;
  limit?: number;
  offset?: number;
}
