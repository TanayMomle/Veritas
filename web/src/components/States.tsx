/**
 * What a screen renders when it cannot render what it is for.
 *
 * Three states and each says something different, because the reader's next
 * action differs: *unavailable* means change a setting, *empty* means run an
 * analysis, *failed* means something broke. Collapsing them into one apology is
 * how a tool teaches people to ignore it - which is the same argument the engine
 * makes about `UNVERIFIABLE` being counted rather than hidden.
 */

import type { ReactNode } from "react";

import { ApiError } from "@/api/client";
import { useCapabilityState, type CapabilityName } from "@/capabilities/CapabilityContext";
import { Card, CardContent, Skeleton } from "@/components/ui/primitives";

export function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card>
      <CardContent className="space-y-1 py-6 text-center">
        <p className="text-sm font-medium">{title}</p>
        <div className="text-sm text-muted-foreground">{children}</div>
      </CardContent>
    </Card>
  );
}

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return <Panel title={title}>{detail}</Panel>;
}

export function ErrorState({ error }: { error: unknown }) {
  if (error instanceof ApiError) {
    return (
      <Panel title={error.isCapabilityUnavailable ? "Not available here" : "Could not load"}>
        <p>{error.message}</p>
        <p className="mt-2 font-mono text-xs">{error.code}</p>
      </Panel>
    );
  }
  const message = error instanceof Error ? error.message : "The request did not complete.";
  return <Panel title="Could not load">{message}</Panel>;
}

export function LoadingRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2" aria-busy="true">
      {Array.from({ length: rows }, (_, index) => (
        <Skeleton key={index} className="h-9 w-full" />
      ))}
    </div>
  );
}

/**
 * Renders `children` only where the deployment supports it.
 *
 * The fallback is the API's own explanation, verbatim. This component never
 * writes a reason of its own - it has none, and inventing one would put a second
 * account of the deployment in the browser.
 */
export function CapabilityGate({
  capability,
  children,
  title,
}: {
  capability: CapabilityName;
  children: ReactNode;
  title?: string;
}) {
  const { get, isLoading, error } = useCapabilityState();
  if (isLoading) return <LoadingRows rows={2} />;
  if (error) return <ErrorState error={error} />;

  const reported = get(capability);
  if (reported === undefined) {
    return <Panel title={title ?? "Not available here"}>This deployment did not report it.</Panel>;
  }
  if (!reported.available) {
    return <Panel title={title ?? "Not available here"}>{reported.detail}</Panel>;
  }
  return <>{children}</>;
}
