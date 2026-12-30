import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./index.css";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./app";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      // Client data changes rarely between screens; refetch when the adviser
      // comes back to the tab rather than on every mount.
      staleTime: 30_000,
      retry: 1,
    },
  },
});

const root = document.getElementById("root");
if (!root) throw new Error("index.html has no #root element");

createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
);
