/**
 * Six routes, and every one of them addressable.
 *
 * A finding has a URL because a finding is a thing people send each other. The
 * identifier is `{analysis_id}:{fingerprint}` - the analysis, because a
 * fingerprint repeats across runs by design, and the fingerprint, because it
 * excludes line numbers and so survives an edit above the line.
 */

import { createBrowserRouter } from "react-router-dom";

import { App } from "@/App";
import { EmptyState } from "@/components/States";
import { AnalysisDetail } from "@/routes/AnalysisDetail";
import { AnalysisHistory } from "@/routes/AnalysisHistory";
import { FindingDetail } from "@/routes/FindingDetail";
import { Repositories } from "@/routes/Repositories";
import { Statistics } from "@/routes/Statistics";

export const routes = [
  {
    path: "/",
    element: <App />,
    children: [
      { index: true, element: <Repositories /> },
      { path: "repositories/:repository", element: <AnalysisHistory /> },
      { path: "repositories/:repository/statistics", element: <Statistics /> },
      { path: "analyses/:analysisId", element: <AnalysisDetail /> },
      { path: "findings/:findingId", element: <FindingDetail /> },
      {
        path: "*",
        element: (
          <EmptyState title="No such page" detail="The address does not match anything here." />
        ),
      },
    ],
  },
];

export const router = createBrowserRouter(routes);
