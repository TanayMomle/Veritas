/**
 * The finding detail page shows the four fields, and states what is missing.
 */

import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Finding } from "@/api/types";
import { FindingDetail } from "@/routes/FindingDetail";
import { capabilities, renderRoute, stubApi } from "@/test/harness";

function finding(overrides: Partial<Finding> = {}): Finding {
  return {
    id: "run-1:abc123",
    analysis_id: "run-1",
    fingerprint: "abc123",
    rule_id: "V001-signature-mismatch",
    verdict: "verified_broken",
    severity: "high",
    message: "Parameter timeout of Client.fetch was renamed to timeout_s.",
    is_actionable: true,
    claim: {
      kind: "parameter_exists",
      subject: "mypkg.client.Client.fetch",
      target: "timeout",
      asserted_value: null,
      asserted_signature: null,
      raw_text: "client.fetch(url, timeout=30)",
      confidence: 0.9,
      is_deterministic: true,
      location: {
        path: "README.md",
        start_line: 42,
        end_line: 42,
        start_column: null,
        end_column: null,
        label: "README.md:42",
      },
      describes: "Client.fetch.timeout",
    },
    evidence: [
      {
        summary: "declared as fetch(self, url, timeout_s=60)",
        expected: "timeout=30",
        actual: "timeout_s=60",
        location: {
          path: "src/mypkg/client.py",
          start_line: 88,
          end_line: 88,
          start_column: null,
          end_column: null,
          label: "src/mypkg/client.py:88",
        },
        describes: "declared as fetch(self, url, timeout_s=60)",
      },
    ],
    changes: [],
    suggested_fix: null,
    ...overrides,
  };
}

function mount(body: Finding) {
  stubApi({ "/api/capabilities": capabilities(), "/api/finding/run-1:abc123": body });
  renderRoute(<FindingDetail />, {
    path: "/findings/run-1:abc123",
    route: "/findings/:findingId",
  });
}

describe("the four fields", () => {
  it("shows the verdict and the rule", async () => {
    mount(finding());
    expect(await screen.findByText("V001-signature-mismatch")).toBeInTheDocument();
    expect(screen.getByText("verified broken")).toBeInTheDocument();
  });

  it("quotes the documentation verbatim", async () => {
    mount(finding());
    expect(await screen.findByText("client.fetch(url, timeout=30)")).toBeInTheDocument();
  });

  it("cites the code, with expected and actual", async () => {
    mount(finding());
    expect(await screen.findByText("src/mypkg/client.py:88")).toBeInTheDocument();
    expect(screen.getByText("timeout=30")).toBeInTheDocument();
    expect(screen.getByText("timeout_s=60")).toBeInTheDocument();
  });

  it("names the edit when the analysis compared two revisions", async () => {
    mount(
      finding({
        changes: [
          {
            kind: "parameter_renamed",
            qualified_name: "mypkg.client.Client.fetch",
            target: "timeout",
            before: "timeout",
            after: "timeout_s",
            previous_qualified_name: null,
            is_breaking: true,
            location: null,
            describes: "parameter_renamed: Client.fetch.timeout (timeout -> timeout_s)",
          },
        ],
      }),
    );
    expect(
      await screen.findByText("parameter_renamed: Client.fetch.timeout (timeout -> timeout_s)"),
    ).toBeInTheDocument();
  });
});

describe("what is missing", () => {
  it("explains an absent cause rather than showing an empty section", async () => {
    mount(finding({ changes: [] }));
    expect(await screen.findByText(/compared one revision against nothing/)).toBeInTheDocument();
  });

  it("explains an absent citation for a finding that did not prove a break", async () => {
    mount(finding({ verdict: "unverifiable", severity: "low", evidence: [] }));
    expect(await screen.findByText(/Only a proven break is required to cite/)).toBeInTheDocument();
  });
});

describe("when the finding does not exist", () => {
  it("shows the API's reason", async () => {
    stubApi({ "/api/capabilities": capabilities() });
    renderRoute(<FindingDetail />, {
      path: "/findings/run-1:missing",
      route: "/findings/:findingId",
    });
    expect(await screen.findByText(/No route for/)).toBeInTheDocument();
  });
});
