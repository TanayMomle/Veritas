/**
 * The shell: navigation, and what this deployment says about itself.
 *
 * The footer is not decoration. It carries the Veritas version and the report
 * schema version the API is serving, because a reader looking at a finding
 * should be able to say which build produced it - and because a client that
 * does not understand a schema version should be able to see the number it does
 * not understand.
 */

import { Link, NavLink, Outlet } from "react-router-dom";

import { useCapabilityState } from "@/capabilities/CapabilityContext";

export function App() {
  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col gap-6 px-4 py-6">
      <Header />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer />
    </div>
  );
}

function Header() {
  return (
    <header className="flex flex-wrap items-baseline justify-between gap-3 border-b pb-3">
      <div className="flex items-baseline gap-3">
        <Link to="/" className="text-base font-semibold tracking-tight">
          Veritas
        </Link>
        <span className="text-xs text-muted-foreground">
          Deterministic documentation findings, as the engine decided them.
        </span>
      </div>
      <nav className="flex gap-4 text-sm">
        <NavLink
          to="/"
          end
          className={({ isActive }) =>
            isActive ? "font-medium underline underline-offset-4" : "text-muted-foreground"
          }
        >
          Repositories
        </NavLink>
      </nav>
    </header>
  );
}

function Footer() {
  const { capabilities, error } = useCapabilityState();
  return (
    <footer className="border-t pt-3 text-xs text-muted-foreground">
      {error ? (
        <span>The API did not report its capabilities.</span>
      ) : capabilities ? (
        <span>
          Veritas {capabilities.version} · report schema {capabilities.report_schema_version} · API{" "}
          {capabilities.api_version}
        </span>
      ) : (
        <span>Loading…</span>
      )}
    </footer>
  );
}
