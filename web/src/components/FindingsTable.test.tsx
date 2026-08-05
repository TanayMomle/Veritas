/**
 * The behaviour a reader touches most: search, filter, sort, page.
 *
 * Every assertion is about the *request* as much as the render, because all
 * four happen on the server. A test that only checked which rows appeared would
 * pass against a client-side filter, which is the bug this file exists to catch.
 */

import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { FindingsTable } from "@/components/FindingsTable";
import { capabilities, findingRow, page, renderRoute, stubApi } from "@/test/harness";

function rows(count: number) {
  return Array.from({ length: count }, (_, index) =>
    findingRow({
      id: `run-1:finding-${index}`,
      fingerprint: `finding-${index}`,
      message: index === 0 ? "Parameter timeout was renamed." : `Finding number ${index}`,
      path: index % 2 === 0 ? "README.md" : "docs/guide.md",
    }),
  );
}

function mount(body: unknown = page(rows(3))) {
  const stub = stubApi({
    "/api/capabilities": capabilities(),
    "/api/findings": body,
  });
  renderRoute(<FindingsTable analysisId="run-1" />);
  return stub;
}

describe("the findings table", () => {
  it("renders a row per finding", async () => {
    mount();
    expect(await screen.findByText("Parameter timeout was renamed.")).toBeInTheDocument();
    expect(screen.getByText("Finding number 1")).toBeInTheDocument();
  });

  it("asks for the analysis it was given", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");
    expect(stub.last("/api/findings")?.searchParams.get("analysis_id")).toBe("run-1");
  });

  it("shows the location and the rule, because a finding is a citation", async () => {
    mount();
    await screen.findByText("Parameter timeout was renamed.");
    expect(screen.getAllByText("README.md:42").length).toBeGreaterThan(0);
    expect(screen.getAllByText("V001-signature-mismatch").length).toBeGreaterThan(0);
  });
});

describe("search", () => {
  it("sends the query to the server rather than filtering locally", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.type(screen.getByLabelText("Search findings"), "timeout");

    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("q")).toBe("timeout");
    });
  });

  it("debounces so a word is one request, not one per keystroke", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");
    const before = stub.requests.length;

    await userEvent.type(screen.getByLabelText("Search findings"), "timeout");
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("q")).toBe("timeout");
    });

    expect(stub.requests.length - before).toBeLessThan("timeout".length);
  });

  it("returns to the first page when the query changes", async () => {
    const stub = mount(page(rows(3), { total: 60, has_more: true }));
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("offset")).toBe("25");
    });

    await userEvent.type(screen.getByLabelText("Search findings"), "a");
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("offset")).toBe("0");
    });
  });
});

describe("filters", () => {
  it("sends a selected verdict", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.click(screen.getByRole("button", { name: "verified broken" }));

    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.getAll("verdict")).toEqual([
        "verified_broken",
      ]);
    });
  });

  it("repeats the parameter when two are selected, because that is a union", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.click(screen.getByRole("button", { name: "verified broken" }));
    await userEvent.click(screen.getByRole("button", { name: "unverifiable" }));

    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.getAll("verdict")).toEqual([
        "verified_broken",
        "unverifiable",
      ]);
    });
  });

  it("deselects on a second click", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    const toggle = screen.getByRole("button", { name: "high" });
    await userEvent.click(toggle);
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.getAll("severity")).toEqual(["high"]);
    });

    // Deselecting returns to a query already in the cache, so the assertion is
    // the state rather than a request: there is deliberately no second fetch
    // for a page this session has already been shown.
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "false");
  });

  it("marks a selected filter as pressed", async () => {
    mount();
    await screen.findByText("Parameter timeout was renamed.");

    const toggle = screen.getByRole("button", { name: "verified broken" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-pressed", "true");
  });

  it("clears every filter at once", async () => {
    mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.type(screen.getByLabelText("Search findings"), "timeout");
    await userEvent.click(screen.getByRole("button", { name: "verified broken" }));
    await userEvent.click(screen.getByRole("button", { name: "high" }));

    await userEvent.click(await screen.findByRole("button", { name: "Clear filters" }));

    expect(screen.getByLabelText("Search findings")).toHaveValue("");
    expect(screen.getByRole("button", { name: "verified broken" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(screen.getByRole("button", { name: "high" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByRole("button", { name: "Clear filters" })).not.toBeInTheDocument();
  });
});

describe("sorting", () => {
  it("sends the field the header names", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.click(screen.getByRole("button", { name: /Severity/ }));

    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("sort")).toBe("severity");
    });
  });

  it("reverses on a second click of the same header", async () => {
    const stub = mount();
    await screen.findByText("Parameter timeout was renamed.");

    const header = screen.getByRole("button", { name: /Rule/ });
    await userEvent.click(header);
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("direction")).toBe("asc");
    });

    await userEvent.click(header);
    await waitFor(() => {
      expect(stub.last("/api/findings")?.searchParams.get("direction")).toBe("desc");
    });
  });

  it("announces the sorted column to assistive technology", async () => {
    mount();
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.click(screen.getByRole("button", { name: /Location/ }));

    await waitFor(() => {
      const header = screen.getAllByRole("columnheader").find((cell) => /Location/.test(cell.textContent ?? ""));
      expect(header).toHaveAttribute("aria-sort", "ascending");
    });
  });
});

describe("pagination", () => {
  it("reports the window and the whole total", async () => {
    mount(page(rows(3), { total: 60, has_more: true }));
    expect(await screen.findByText("1–3 of 60")).toBeInTheDocument();
  });

  it("cannot go back from the first page", async () => {
    mount(page(rows(3), { total: 60, has_more: true }));
    await screen.findByText("Parameter timeout was renamed.");
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
  });

  it("cannot go forward from the last page", async () => {
    mount(page(rows(3)));
    await screen.findByText("Parameter timeout was renamed.");
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });
});

describe("empty and failing states", () => {
  it("distinguishes a filtered-out table from an empty analysis", async () => {
    const stub = mount(page([]));
    expect(await screen.findByText("No findings match")).toBeInTheDocument();
    expect(screen.getByText(/no findings at all/)).toBeInTheDocument();
    expect(stub.urls().some((url) => url.startsWith("/api/findings"))).toBe(true);
  });

  it("tells the reader to clear filters when a filter emptied the table", async () => {
    stubApi({
      "/api/capabilities": capabilities(),
      "/api/findings": (url: URL) =>
        url.searchParams.get("q") ? page([]) : page(rows(2)),
    });
    renderRoute(<FindingsTable analysisId="run-1" />);
    await screen.findByText("Parameter timeout was renamed.");

    await userEvent.type(screen.getByLabelText("Search findings"), "nothing");

    expect(await screen.findByText(/Clear the filters/)).toBeInTheDocument();
  });

  it("shows the API's own reason when the request fails", async () => {
    stubApi({ "/api/capabilities": capabilities() });
    renderRoute(<FindingsTable analysisId="missing" />);
    expect(await screen.findByText(/No route for/)).toBeInTheDocument();
  });
});
