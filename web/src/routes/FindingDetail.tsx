/**
 * One finding, in the four fields the product leads with.
 *
 * Claim, evidence, cause, verdict - and every one of them read off the model.
 * There is no branch on this page where the dashboard writes a sentence of its
 * own about anybody's code, which is the same constraint the pull-request
 * comment is built under.
 *
 * `because:` is absent on a full scan and says so, rather than being omitted.
 * An empty section a reader cannot explain is worse than a stated limit.
 */

import { Link, useParams } from "react-router-dom";

import { useFinding } from "@/api/queries";
import type { Change, Claim, Evidence, Location } from "@/api/types";
import { ErrorState, LoadingRows } from "@/components/States";
import { SeverityBadge, VerdictBadge } from "@/components/Verdicts";
import { Badge, Card, CardContent, CardHeader, CardTitle } from "@/components/ui/primitives";

export function FindingDetail() {
  const { findingId = "" } = useParams();
  const { data, error } = useFinding(findingId);

  if (error) return <ErrorState error={error} />;
  if (!data) return <LoadingRows rows={4} />;

  return (
    <article className="space-y-4">
      <header className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <code className="font-mono text-sm font-semibold">{data.rule_id}</code>
          <VerdictBadge verdict={data.verdict} />
          <SeverityBadge severity={data.severity} />
        </div>
        <h1 className="text-lg font-medium">{data.message}</h1>
        <p className="text-sm text-muted-foreground">
          <Link className="underline-offset-2 hover:underline" to={`/analyses/${data.analysis_id}`}>
            Back to the analysis
          </Link>
        </p>
      </header>

      <ClaimCard claim={data.claim} />
      <EvidenceCard evidence={data.evidence} />
      <ChangesCard changes={data.changes} />

      {data.suggested_fix && (
        <Card>
          <CardHeader>
            <CardTitle>Suggested rewrite</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            <Field label="original">{data.suggested_fix.original}</Field>
            <Field label="replacement">{data.suggested_fix.replacement}</Field>
            <p className="text-sm text-muted-foreground">{data.suggested_fix.rationale}</p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Identity</CardTitle>
        </CardHeader>
        <CardContent className="space-y-1 text-sm">
          <p className="text-muted-foreground">
            The fingerprint excludes line numbers, so this is the same finding after an unrelated
            edit moves it down the page — which is how a pull-request comment is updated instead of
            duplicated.
          </p>
          <code className="font-mono text-xs">{data.fingerprint}</code>
        </CardContent>
      </Card>
    </article>
  );
}

function ClaimCard({ claim }: { claim: Claim }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Claim</CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="neutral">{claim.kind}</Badge>
          <code className="font-mono text-xs">{claim.subject}</code>
          {claim.target && <code className="font-mono text-xs">.{claim.target}</code>}
          <LocationLabel location={claim.location} />
        </div>
        <Quote>{claim.raw_text}</Quote>
        {claim.asserted_signature && (
          <Field label="documented signature">{claim.asserted_signature.rendered}</Field>
        )}
        {claim.asserted_value !== null && (
          <Field label="documented value">{claim.asserted_value}</Field>
        )}
        <p className="text-xs text-muted-foreground">
          Extraction confidence {claim.confidence.toFixed(2)} — how sure Veritas is that it read the
          documentation correctly, never how likely the documentation is to be wrong.
        </p>
      </CardContent>
    </Card>
  );
}

function EvidenceCard({ evidence }: { evidence: Evidence[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Evidence</CardTitle>
      </CardHeader>
      <CardContent>
        {evidence.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            None. Only a proven break is required to cite the code; this finding did not reach one.
          </p>
        ) : (
          <ul className="space-y-3">
            {evidence.map((item, index) => (
              <li key={index} className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm">{item.summary}</span>
                  <LocationLabel location={item.location} />
                </div>
                {item.expected !== null && <Field label="documented">{item.expected}</Field>}
                {item.actual !== null && <Field label="actual">{item.actual}</Field>}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function ChangesCard({ changes }: { changes: Change[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>Because</CardTitle>
      </CardHeader>
      <CardContent>
        {changes.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No edit is named. This analysis compared one revision against nothing, so the
            contradiction is proven but its cause was never computed.
          </p>
        ) : (
          <ul className="space-y-2">
            {changes.map((change, index) => (
              <li key={index} className="flex flex-wrap items-center gap-2">
                <Badge tone={change.is_breaking ? "broken" : "stale"}>{change.kind}</Badge>
                <code className="font-mono text-xs">{change.describes}</code>
                {change.location && <LocationLabel location={change.location} />}
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}

function LocationLabel({ location }: { location: Location }) {
  return (
    <code className="font-mono text-xs text-muted-foreground">{location.label}</code>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <p className="flex flex-wrap items-baseline gap-2 text-sm">
      <span className="w-40 shrink-0 text-xs text-muted-foreground">{label}</span>
      <code className="font-mono text-xs">{children}</code>
    </p>
  );
}

function Quote({ children }: { children: React.ReactNode }) {
  return (
    <blockquote className="border-l-2 border-border bg-muted/50 px-3 py-2 font-mono text-xs">
      {children}
    </blockquote>
  );
}
