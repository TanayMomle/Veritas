/**
 * The overview: every repository the store has seen, and its latest analysis.
 *
 * A repository is not an entity Veritas manages - there is nothing to create,
 * configure or delete - so this screen has one action, and it exists only where
 * the deployment reports that it can run an analysis.
 */

import { Link } from "react-router-dom";

import { useRepositories, useRunAnalysis } from "@/api/queries";
import { CAPABILITY, useCapability } from "@/capabilities/CapabilityContext";
import { EmptyState, ErrorState, LoadingRows } from "@/components/States";
import { VerdictCounts } from "@/components/Verdicts";
import {
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
} from "@/components/ui/primitives";
import { formatInstant, shortRevision } from "@/lib/utils";
import { useState } from "react";

export function Repositories() {
  const { data, error } = useRepositories();

  if (error) return <ErrorState error={error} />;
  if (!data) return <LoadingRows rows={3} />;

  return (
    <div className="space-y-4">
      <RunAnalysis />
      {data.items.length === 0 ? (
        <EmptyState
          title="Nothing has been analysed yet"
          detail="Run `veritas analyze` and store the result, or request an analysis above."
        />
      ) : (
        <ul className="grid gap-3 md:grid-cols-2">
          {data.items.map((repository) => (
            <li key={repository.repository}>
              <Card>
                <CardHeader>
                  <CardTitle>
                    <Link
                      className="underline-offset-2 hover:underline"
                      to={`/repositories/${encodeURIComponent(repository.repository)}`}
                    >
                      {repository.repository}
                    </Link>
                  </CardTitle>
                  <CardDescription>
                    {repository.analysis_count}{" "}
                    {repository.analysis_count === 1 ? "analysis" : "analyses"} · last at{" "}
                    {formatInstant(repository.latest.started_at)} ·{" "}
                    <code className="font-mono">
                      {shortRevision(repository.latest.target.head_revision)}
                    </code>
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <VerdictCounts counts={repository.latest.counts} />
                  {repository.latest.stats.parse_failures > 0 && (
                    <p className="text-xs text-broken">
                      {repository.latest.stats.parse_failures} file(s) failed to parse in the last
                      analysis; its findings do not cover them.
                    </p>
                  )}
                </CardContent>
              </Card>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/**
 * Requesting an analysis, where the deployment offers it.
 *
 * Rendered as the API's own refusal otherwise - naming the setting - rather than
 * hidden. A reader who cannot find the button assumes the feature does not
 * exist; a reader told which variable is unset can set it.
 */
function RunAnalysis() {
  const capability = useCapability(CAPABILITY.analysis);
  const [repository, setRepository] = useState("");
  const run = useRunAnalysis();

  if (!capability) return null;
  if (!capability.available) {
    return (
      <Card>
        <CardHeader>
          <CardTitle>Analyses are not run from here</CardTitle>
        </CardHeader>
        <CardContent className="text-sm text-muted-foreground">{capability.detail}</CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Analyse a repository</CardTitle>
        <CardDescription>{capability.detail}</CardDescription>
      </CardHeader>
      <CardContent>
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (repository.trim()) run.mutate(repository.trim());
          }}
        >
          <Input
            className="max-w-xs"
            aria-label="Repository name"
            placeholder="repository name"
            value={repository}
            onChange={(event) => setRepository(event.target.value)}
          />
          <Button type="submit" disabled={run.isPending || repository.trim() === ""}>
            {run.isPending ? "Analysing…" : "Analyse"}
          </Button>
          {run.error && <ErrorState error={run.error} />}
        </form>
      </CardContent>
    </Card>
  );
}
