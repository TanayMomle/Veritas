/**
 * Query keys and hooks.
 *
 * Analyses are immutable once stored - an analysis is a run that happened - so
 * everything read here is cached indefinitely and never refetched on window
 * focus. The one thing that changes is *which* analyses exist, and the only
 * thing that changes it is this application asking for a new one, which
 * invalidates exactly the lists that could have grown.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api } from "./client";
import type { FindingQuery } from "./types";

export const keys = {
  capabilities: ["capabilities"] as const,
  repositories: ["repositories"] as const,
  analyses: (repository?: string, limit?: number, offset?: number) =>
    ["analyses", repository ?? null, limit ?? null, offset ?? null] as const,
  analysis: (analysisId: string) => ["analysis", analysisId] as const,
  findings: (query: FindingQuery) => ["findings", query] as const,
  finding: (findingId: string) => ["finding", findingId] as const,
  statistics: (repository?: string) => ["statistics", repository ?? null] as const,
};

/** A stored analysis never changes, so nothing that reads one goes stale. */
const IMMUTABLE = { staleTime: Infinity, gcTime: Infinity } as const;

/** A 404 or a capability refusal will not become a different answer on retry. */
function retry(count: number, error: unknown): boolean {
  if (error instanceof ApiError && (error.isNotFound || error.isCapabilityUnavailable)) {
    return false;
  }
  return count < 2;
}

export function useCapabilities() {
  return useQuery({ queryKey: keys.capabilities, queryFn: api.capabilities, ...IMMUTABLE, retry });
}

export function useRepositories() {
  return useQuery({ queryKey: keys.repositories, queryFn: api.repositories, retry });
}

export function useAnalyses(repository?: string, limit?: number, offset?: number) {
  return useQuery({
    queryKey: keys.analyses(repository, limit, offset),
    queryFn: () => api.analyses({ repository, limit, offset }),
    retry,
  });
}

export function useAnalysis(analysisId: string) {
  return useQuery({
    queryKey: keys.analysis(analysisId),
    queryFn: () => api.analysis(analysisId),
    ...IMMUTABLE,
    retry,
  });
}

export function useFindings(query: FindingQuery, enabled = true) {
  return useQuery({
    queryKey: keys.findings(query),
    queryFn: () => api.findings(query),
    ...IMMUTABLE,
    // A filter change replaces the whole table with a spinner otherwise, which
    // makes a search box feel broken. The previous page stays until the next
    // one arrives.
    placeholderData: (previous) => previous,
    enabled,
    retry,
  });
}

export function useFinding(findingId: string) {
  return useQuery({
    queryKey: keys.finding(findingId),
    queryFn: () => api.finding(findingId),
    ...IMMUTABLE,
    retry,
  });
}

export function useStatistics(repository?: string) {
  return useQuery({
    queryKey: keys.statistics(repository),
    queryFn: () => api.statistics({ repository }),
    retry,
  });
}

/** Requesting an analysis is the only thing here that changes what exists. */
export function useRunAnalysis() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (repository: string) => api.runAnalysis(repository),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: keys.repositories });
      void client.invalidateQueries({ queryKey: ["analyses"] });
      void client.invalidateQueries({ queryKey: ["statistics"] });
    },
  });
}
