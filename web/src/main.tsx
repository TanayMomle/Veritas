import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router-dom";

import { CapabilityProvider } from "@/capabilities/CapabilityContext";
import { router } from "@/routes/router";

import "./index.css";

// A stored analysis is a run that happened; nothing about it changes. Refetching
// on window focus would spend requests to re-download the same bytes, so it is
// off, and the two things that *can* change - which analyses exist - are
// invalidated explicitly by the mutation that changes them.
const client = new QueryClient({
  defaultOptions: {
    queries: { refetchOnWindowFocus: false, refetchOnReconnect: false },
  },
});

const container = document.getElementById("root");
if (!container) throw new Error("the #root element is missing from index.html");

createRoot(container).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <CapabilityProvider>
        <RouterProvider router={router} />
      </CapabilityProvider>
    </QueryClientProvider>
  </StrictMode>,
);
