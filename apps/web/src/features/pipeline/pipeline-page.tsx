/**
 * Every case in one sortable, filterable table (AG Grid Community). Active
 * cases by default; "Show completed" and "Show not proceeding" ask the API for
 * those too and are kept in the address, so a refresh or bookmark keeps them.
 * Search and the Stage/Type dropdowns filter in the browser.
 */
import "@/lib/ag-grid";

import type { ColDef, ICellRendererParams, IRowNode, RowClassParams } from "ag-grid-community";
import { AgGridReact } from "ag-grid-react";
import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";

import { $api } from "@/api/client";
import type { CaseRow, MortgageType, Stage } from "@/api/types";
import { DueBadge } from "@/components/due-badge";
import { StageBar } from "@/components/stage-bar";
import { Input } from "@/components/ui/input";
import { gridTheme } from "@/lib/ag-grid";
import { daysOverdue, formatPence, formatShortDate, ukToday } from "@/lib/format";
import { MORTGAGE_TYPE_LABELS } from "@/lib/mortgage-types";
import { NOT_PROCEEDING_LABELS } from "@/lib/not-proceeding";
import { STAGES, stageNumber } from "@/lib/stages";

type Include = "complete" | "not_proceeding";

function includeFrom(params: URLSearchParams): Include[] {
  return params
    .getAll("include")
    .filter((value): value is Include => value === "complete" || value === "not_proceeding")
    .sort();
}

function money(value: number | null): string {
  return value === null ? "–" : formatPence(value);
}

/** Dates sort oldest first, with "no date" always at the end. */
function compareDates(a: string | null, b: string | null): number {
  if (a === b) return 0;
  if (a === null) return 1;
  if (b === null) return -1;
  return a < b ? -1 : 1;
}

function ClientCell({ data }: ICellRendererParams<CaseRow>) {
  if (!data) return null;
  return (
    <span>
      <Link to={`/cases/${data.id}`} className="font-medium hover:text-primary hover:underline">
        {data.client_name}
      </Link>{" "}
      <span className="font-mono text-xs text-muted-foreground">
        {data.client_reference ?? "No ref"}
      </span>
    </span>
  );
}

function NextContactCell({ data, context }: ICellRendererParams<CaseRow, unknown, GridContext>) {
  if (!data) return null;
  if (data.not_proceeding_reason) {
    return (
      <span className="rounded-sm bg-muted px-1.5 py-0.5 text-xs font-medium text-muted-foreground">
        Not proceeding · {NOT_PROCEEDING_LABELS[data.not_proceeding_reason]}
      </span>
    );
  }
  if (data.next_contact_date === null) return <span className="text-placeholder">Not set</span>;
  const late = daysOverdue(data.next_contact_date, context.today);
  return (
    <span className="flex items-center gap-2">
      <span className="tabular-nums">{formatShortDate(data.next_contact_date)}</span>
      {late >= 0 && data.stage !== "complete" && <DueBadge daysOverdue={late} />}
    </span>
  );
}

type GridContext = { today: string };

const COLUMNS: ColDef<CaseRow>[] = [
  {
    headerName: "Client",
    colId: "client",
    valueGetter: (p) => p.data?.client_name,
    getQuickFilterText: (p) => `${p.data.client_name} ${p.data.client_reference ?? ""}`,
    cellRenderer: ClientCell,
    flex: 2.2,
    minWidth: 220,
  },
  {
    headerName: "Type",
    field: "mortgage_type",
    valueFormatter: (p) => (p.value ? MORTGAGE_TYPE_LABELS[p.value as MortgageType] : ""),
    getQuickFilterText: () => "",
    flex: 1.1,
    minWidth: 130,
  },
  {
    headerName: "Stage",
    field: "stage",
    // Sorts in stage order (new lead … complete), not alphabetically.
    comparator: (a: Stage, b: Stage) => stageNumber(a) - stageNumber(b),
    cellRenderer: ({ value }: ICellRendererParams<CaseRow, Stage>) =>
      value ? <StageBar stage={value} /> : null,
    getQuickFilterText: () => "",
    flex: 1.7,
    minWidth: 190,
  },
  {
    headerName: "Lender",
    field: "lender",
    valueFormatter: (p) => (p.value as string | null) ?? "–",
    flex: 1.2,
    minWidth: 130,
  },
  {
    headerName: "Loan",
    field: "loan_amount_pence",
    valueFormatter: (p) => money(p.value as number | null),
    getQuickFilterText: () => "",
    type: "rightAligned",
    cellClass: "tabular-nums",
    flex: 1,
    minWidth: 110,
  },
  {
    headerName: "Property value",
    field: "property_value_pence",
    valueFormatter: (p) => money(p.value as number | null),
    getQuickFilterText: () => "",
    type: "rightAligned",
    cellClass: "tabular-nums",
    flex: 1,
    minWidth: 120,
  },
  {
    headerName: "Expected fee",
    field: "expected_proc_fee_pence",
    valueFormatter: (p) => money(p.value as number | null),
    getQuickFilterText: () => "",
    type: "rightAligned",
    cellClass: "tabular-nums",
    flex: 0.9,
    minWidth: 110,
  },
  {
    headerName: "Next contact",
    field: "next_contact_date",
    comparator: compareDates,
    cellRenderer: NextContactCell,
    getQuickFilterText: () => "",
    flex: 1.5,
    minWidth: 180,
  },
];

const selectClass =
  "h-8.5 rounded-sm border border-input bg-card px-2 text-[13px] outline-none focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25";

export function PipelinePage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  // The toggles live here, so a tick shows at once; they're copied to the
  // address (below) so a refresh or bookmark keeps them.
  const [include, setInclude] = useState<Include[]>(() => includeFrom(searchParams));
  const pipeline = $api.useQuery("get", "/api/cases", { params: { query: { include } } });

  const [search, setSearch] = useState("");
  const [stage, setStage] = useState<Stage | "">("");
  const [type, setType] = useState<MortgageType | "">("");
  const [shown, setShown] = useState<number | null>(null);
  const context = useMemo<GridContext>(() => ({ today: ukToday(new Date()) }), []);

  function toggle(value: Include, on: boolean) {
    const next = new Set(include);
    if (on) next.add(value);
    else next.delete(value);
    const sorted = [...next].sort();
    setInclude(sorted);
    setSearchParams(
      sorted.map((v): [string, string] => ["include", v]),
      { replace: true },
    );
  }

  // AG Grid asks these on every filter pass. New functions (when a dropdown
  // changes) make the grid filter again by itself.
  const isExternalFilterPresent = useCallback(() => stage !== "" || type !== "", [stage, type]);
  const doesExternalFilterPass = useCallback(
    (node: IRowNode<CaseRow>) =>
      (stage === "" || node.data?.stage === stage) &&
      (type === "" || node.data?.mortgage_type === type),
    [stage, type],
  );

  const total = pipeline.data?.cases.length ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Pipeline</h1>
          <p className="text-muted-foreground" role="status" data-testid="case-count">
            {pipeline.data &&
              (shown !== null && shown !== total
                ? `${String(shown)} of ${String(total)} cases`
                : `${String(total)} ${total === 1 ? "case" : "cases"}`)}
          </p>
        </div>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <Input
          type="search"
          aria-label="Search client, reference or lender"
          placeholder="Search client, reference or lender"
          className="w-72"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
          }}
        />
        <select
          aria-label="Stage"
          className={selectClass}
          value={stage}
          onChange={(e) => {
            setStage(e.target.value as Stage | "");
          }}
        >
          <option value="">All stages</option>
          {STAGES.map((s) => (
            <option key={s.value} value={s.value}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          aria-label="Type"
          className={selectClass}
          value={type}
          onChange={(e) => {
            setType(e.target.value as MortgageType | "");
          }}
        >
          <option value="">All types</option>
          {Object.entries(MORTGAGE_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <div className="ml-auto flex items-center gap-4 text-[13px]">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={include.includes("complete")}
              onChange={(e) => {
                toggle("complete", e.target.checked);
              }}
            />
            Show completed
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={include.includes("not_proceeding")}
              onChange={(e) => {
                toggle("not_proceeding", e.target.checked);
              }}
            />
            Show not proceeding
          </label>
        </div>
      </div>

      {pipeline.isError && (
        <p role="alert" className="text-destructive">
          Cases couldn&apos;t be loaded. Please refresh the page.
        </p>
      )}

      <div className="min-w-0">
        <AgGridReact<CaseRow>
          theme={gridTheme}
          rowData={pipeline.data?.cases}
          loading={pipeline.isPending}
          columnDefs={COLUMNS}
          defaultColDef={{ sortable: true, resizable: true, suppressMovable: true }}
          getRowId={(p) => p.data.id}
          context={context}
          // Every row in the page (hundreds at most), so the page itself scrolls.
          domLayout="autoHeight"
          // Eight columns: draw them all rather than only those on screen.
          suppressColumnVirtualisation
          quickFilterText={search}
          isExternalFilterPresent={isExternalFilterPresent}
          doesExternalFilterPass={doesExternalFilterPass}
          getRowClass={(p: RowClassParams<CaseRow>) =>
            p.data?.not_proceeding_reason ? "text-muted-foreground" : undefined
          }
          onRowClicked={(e) => {
            // Clicks on the client link navigate by themselves.
            const target = e.event?.target;
            if (target instanceof Element && target.closest("a")) return;
            if (e.data) void navigate(`/cases/${e.data.id}`);
          }}
          onModelUpdated={(e) => {
            setShown(e.api.getDisplayedRowCount());
          }}
          overlayNoRowsTemplate="No cases match."
          rowClass="cursor-pointer"
        />
      </div>
    </div>
  );
}
