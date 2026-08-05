/**
 * The dashboard adapts to the backend rather than assuming it.
 *
 * The assertion that matters throughout: what a gated surface renders is the
 * API's *own* reason, verbatim. A fallback that wrote its own explanation would
 * be a second account of the deployment living in the browser, and the two would
 * disagree the first time a setting changed.
 */

import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CAPABILITY } from "@/capabilities/CapabilityContext";
import { CapabilityGate } from "@/components/States";
import { capabilities, capability, renderRoute, stubApi } from "@/test/harness";

function mount(report: unknown) {
  stubApi({ "/api/capabilities": report });
  renderRoute(
    <CapabilityGate capability={CAPABILITY.history}>
      <p>the history table</p>
    </CapabilityGate>,
  );
}

describe("a capability that is available", () => {
  it("renders what it guards", async () => {
    mount(capabilities(capability("history", true, "Analyses from previous runs are readable.")));
    expect(await screen.findByText("the history table")).toBeInTheDocument();
  });
});

describe("a capability that is not", () => {
  it("renders the API's reason instead of the content", async () => {
    const detail = "Only analyses recorded since this process started are readable.";
    mount(capabilities(capability("history", false, detail)));

    expect(await screen.findByText(detail)).toBeInTheDocument();
    expect(screen.queryByText("the history table")).not.toBeInTheDocument();
  });

  it("names the setting when the API names it", async () => {
    mount(
      capabilities(
        capability("history", false, "…because VERITAS_DATABASE_URL does not name a durable store."),
      ),
    );
    expect(await screen.findByText(/VERITAS_DATABASE_URL/)).toBeInTheDocument();
  });
});

describe("a capability the deployment did not report", () => {
  it("says so rather than assuming either way", async () => {
    mount(capabilities(capability("persistence", true)));
    expect(await screen.findByText(/did not report it/)).toBeInTheDocument();
    expect(screen.queryByText("the history table")).not.toBeInTheDocument();
  });
});

describe("when the capability report itself fails", () => {
  it("shows the failure rather than the guarded content", async () => {
    stubApi({});
    renderRoute(
      <CapabilityGate capability={CAPABILITY.history}>
        <p>the history table</p>
      </CapabilityGate>,
    );
    expect(await screen.findByText(/No route for/)).toBeInTheDocument();
    expect(screen.queryByText("the history table")).not.toBeInTheDocument();
  });
});
