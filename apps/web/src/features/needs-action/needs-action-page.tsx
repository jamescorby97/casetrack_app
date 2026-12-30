/**
 * Where advisers land: cases due for contact today or earlier (most overdue
 * first), then active cases nobody has set a next contact date for. Closed
 * cases never appear (decided in step 4 of the backend).
 */
import type * as React from "react";

import { $api } from "@/api/client";
import { CaseTable } from "@/components/case-table";
import { DueBadge } from "@/components/due-badge";
import { NewLeadButton } from "@/components/new-lead-button";
import { formatShortDate, formatUkDate, formatUkToday } from "@/lib/format";

export function NeedsActionPage() {
  const query = $api.useQuery("get", "/api/cases/needs-action");

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="text-xs font-medium text-muted-foreground">{formatUkToday(new Date())}</p>
          <h1 className="mt-0.5 text-2xl font-semibold tracking-tight">Needs action</h1>
        </div>
        <NewLeadButton />
      </header>

      {query.isPending && <p className="text-muted-foreground">Loading cases…</p>}
      {query.isError && (
        <p role="alert" className="text-destructive">
          Cases couldn&apos;t be loaded. Please refresh the page.
        </p>
      )}

      {query.data && query.data.due.length + query.data.no_next_contact.length === 0 && (
        <div className="rounded-lg border bg-card px-6 py-10 text-center">
          <p className="font-medium">Nothing needs you today.</p>
          <p className="mt-1 text-muted-foreground">
            Cases appear here when their next contact date arrives.
          </p>
        </div>
      )}

      {query.data && query.data.due.length > 0 && (
        <Section title="Due for contact" count={query.data.due.length}>
          <CaseTable
            caption="Cases due for contact, most overdue first"
            rows={query.data.due}
            lastColumn={{
              header: "Next contact",
              cell: (row) => (
                <span className="flex items-center gap-2">
                  <span className="tabular-nums">
                    {row.next_contact_date && formatShortDate(row.next_contact_date)}
                  </span>
                  <DueBadge daysOverdue={row.days_overdue} />
                </span>
              ),
            }}
          />
        </Section>
      )}

      {query.data && query.data.no_next_contact.length > 0 && (
        <Section title="No next contact set" count={query.data.no_next_contact.length}>
          <CaseTable
            caption="Active cases with no next contact date, oldest first"
            rows={query.data.no_next_contact}
            lastColumn={{
              header: "Added",
              cell: (row) => <span className="tabular-nums">{formatUkDate(row.created_at)}</span>,
            }}
          />
        </Section>
      )}
    </div>
  );
}

function Section({
  title,
  count,
  children,
}: {
  title: string;
  count: number;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-sm font-semibold">
        {title} <span className="font-normal text-muted-foreground">· {count}</span>
      </h2>
      {children}
    </section>
  );
}
