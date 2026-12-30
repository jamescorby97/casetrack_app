/**
 * Temporary start page: proves the theme, the proxy and the generated API
 * client work. Replaced by the login screen in the next step.
 */
import { $api } from "@/api/client";
import { DueBadge } from "@/components/due-badge";
import { StageBar } from "@/components/stage-bar";
import { Button } from "@/components/ui/button";
import { formatPence } from "@/lib/format";

export function App() {
  const health = $api.useQuery("get", "/api/health");

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-6 p-8">
      <header>
        <p className="text-xs font-medium text-muted-foreground">Setup check</p>
        <h1 className="text-2xl font-semibold tracking-tight">Casetrack</h1>
      </header>

      <section className="flex flex-col gap-4 rounded-lg border bg-card p-6">
        <p>
          API:{" "}
          <span role="status">
            {health.isPending
              ? "checking…"
              : health.data?.status === "ok"
                ? "connected"
                : "not reachable (is the API running?)"}
          </span>
        </p>
        <div className="flex flex-wrap gap-2">
          <Button>Add case</Button>
          <Button variant="outline">Add client</Button>
          <Button variant="ghost">Cancel</Button>
        </div>
        <div className="flex flex-wrap items-center gap-6">
          <StageBar stage="docs_outstanding" />
          <DueBadge daysOverdue={7} />
          <DueBadge daysOverdue={0} />
          <span className="tabular-nums">{formatPence(28_500_000)}</span>
          <span className="font-mono text-xs text-muted-foreground">CLA000412</span>
        </div>
      </section>
    </main>
  );
}
