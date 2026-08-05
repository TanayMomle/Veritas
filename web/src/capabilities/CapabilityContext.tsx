/**
 * What this deployment can do, read once and available everywhere.
 *
 * The dashboard is capability-driven: no screen assumes persistence, history or
 * the ability to run an analysis exists. What a surface that cannot work renders
 * is the API's own reason for it - "history is unavailable because
 * `VERITAS_DATABASE_URL` does not name a durable store" - because a reader who
 * is told *what* is missing can fix it, and a reader shown an empty table
 * cannot.
 */

import { createContext, useContext, type ReactNode } from "react";

import { useCapabilities } from "@/api/queries";
import type { Capabilities, Capability } from "@/api/types";

/** The names the API reports. Kept in one place so a typo is a type error. */
export const CAPABILITY = {
  persistence: "persistence",
  history: "history",
  analysis: "analysis",
  revisionComparison: "revision_comparison",
  remediation: "remediation",
  embeddings: "embeddings",
} as const;

export type CapabilityName = (typeof CAPABILITY)[keyof typeof CAPABILITY];

export interface CapabilityState {
  capabilities: Capabilities | undefined;
  isLoading: boolean;
  error: Error | null;
  get: (name: CapabilityName) => Capability | undefined;
  has: (name: CapabilityName) => boolean;
}

const CapabilityContext = createContext<CapabilityState | null>(null);

export function CapabilityProvider({ children }: { children: ReactNode }) {
  const { data, isLoading, error } = useCapabilities();
  const get = (name: CapabilityName) =>
    data?.capabilities.find((capability) => capability.name === name);
  const value: CapabilityState = {
    capabilities: data,
    isLoading,
    error: error as Error | null,
    get,
    // Unknown until the report arrives, and *false* until then rather than
    // true: offering a button that will 503 is worse than showing it a moment
    // late.
    has: (name) => get(name)?.available ?? false,
  };
  return <CapabilityContext.Provider value={value}>{children}</CapabilityContext.Provider>;
}

export function useCapabilityState(): CapabilityState {
  const state = useContext(CapabilityContext);
  if (state === null) {
    throw new Error("useCapabilityState must be used inside a CapabilityProvider");
  }
  return state;
}

export function useCapability(name: CapabilityName): Capability | undefined {
  return useCapabilityState().get(name);
}
