/**
 * The overview, and the one action the dashboard has.
 */

import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Repositories } from "@/routes/Repositories";
import { capabilities, capability, page, renderRoute, stubApi, summary } from "@/test/harness";

const repository = {
  repository: "acme/widgets",
  analysis_count: 3,
  latest: summary({
    counts: {
      by_verdict: {
        verified_broken: 4,
        likely_stale: 0,
        verified_consistent: 6,
        unverifiable: 2,
      },
      by_severity: { critical: 0, high: 2, medium: 2, low: 8 },
    },
  }),
};

function mount(report = capabilities(), body: unknown = page([repository])) {
  stubApi({ "/api/capabilities": report, "/api/repositories": body });
  renderRoute(<Repositories />);
}

describe("the overview", () => {
  it("lists each repository with its latest counts", async () => {
    mount();
    expect(await screen.findByText("acme/widgets")).toBeInTheDocument();
    expect(screen.getByText("4")).toBeInTheDocument();
  });

  it("shows every verdict count, including the zeroes", async () => {
    mount();
    await screen.findByText("acme/widgets");
    for (const label of ["verified broken", "likely stale", "unverifiable", "verified consistent"]) {
      expect(screen.getByText(label)).toBeInTheDocument();
    }
  });

  it("warns when the latest analysis could not read part of the repository", async () => {
    mount(
      capabilities(),
      page([
        {
          ...repository,
          latest: summary({
            stats: {
              files_scanned: 4,
              files_skipped: 0,
              parse_failures: 2,
              symbols_indexed: 9,
              documents_scanned: 3,
              claims_extracted: 7,
            },
          }),
        },
      ]),
    );
    expect(await screen.findByText(/failed to parse/)).toBeInTheDocument();
  });

  it("says nothing has been analysed rather than showing an empty grid", async () => {
    mount(capabilities(), page([]));
    expect(await screen.findByText("Nothing has been analysed yet")).toBeInTheDocument();
  });
});

describe("requesting an analysis", () => {
  it("offers the form where the deployment supports it", async () => {
    mount(capabilities(capability("analysis", true, "Repositories under /srv can be analysed.")));
    expect(await screen.findByLabelText("Repository name")).toBeInTheDocument();
  });

  it("shows the API's reason where it does not, instead of hiding the feature", async () => {
    mount(
      capabilities(
        capability("analysis", false, "Set VERITAS_REPOSITORY_ROOT to the directory repositories live under."),
      ),
    );
    expect(await screen.findByText(/VERITAS_REPOSITORY_ROOT/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Repository name")).not.toBeInTheDocument();
  });
});
