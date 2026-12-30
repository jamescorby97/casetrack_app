/** Every client, searchable and sortable (AG Grid Community). */
import "@/lib/ag-grid";

import type { ColDef, ICellRendererParams } from "ag-grid-community";
import { AgGridReact } from "ag-grid-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { NewLeadButton } from "@/components/new-lead-button";
import { Input } from "@/components/ui/input";
import { gridTheme } from "@/lib/ag-grid";
import { householdName } from "@/lib/clients";
import { formatUkDate } from "@/lib/format";

type Client = components["schemas"]["ClientResponse"];

function both(client: Client, field: "email" | "phone"): string {
  return [client.first_applicant[field], client.second_applicant?.[field]]
    .filter((value): value is string => Boolean(value))
    .join(", ");
}

function NameCell({ data }: ICellRendererParams<Client>) {
  if (!data) return null;
  return (
    <Link to={`/clients/${data.id}`} className="font-medium hover:text-primary hover:underline">
      {householdName(data)}
    </Link>
  );
}

const COLUMNS: ColDef<Client>[] = [
  {
    headerName: "Client",
    colId: "name",
    valueGetter: (p) => (p.data ? householdName(p.data) : ""),
    cellRenderer: NameCell,
    flex: 2,
    minWidth: 220,
  },
  {
    headerName: "Reference",
    field: "client_reference",
    valueFormatter: (p) => (p.value as string | null) ?? "–",
    cellClass: "font-mono text-xs",
    flex: 1,
    minWidth: 120,
  },
  {
    headerName: "Email",
    colId: "email",
    valueGetter: (p) => (p.data ? both(p.data, "email") : ""),
    flex: 2,
    minWidth: 200,
  },
  {
    headerName: "Phone",
    colId: "phone",
    valueGetter: (p) => (p.data ? both(p.data, "phone") : ""),
    flex: 1.3,
    minWidth: 140,
  },
  {
    headerName: "Added",
    field: "created_at",
    valueFormatter: (p) => (p.value ? formatUkDate(p.value as string) : ""),
    getQuickFilterText: () => "",
    flex: 1,
    minWidth: 120,
  },
];

export function ClientsPage() {
  const navigate = useNavigate();
  const clients = $api.useQuery("get", "/api/clients");
  const [search, setSearch] = useState("");
  const [shown, setShown] = useState<number | null>(null);
  const total = clients.data?.clients.length ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Clients</h1>
          <p className="text-muted-foreground" role="status" data-testid="client-count">
            {clients.data &&
              (shown !== null && shown !== total
                ? `${String(shown)} of ${String(total)} clients`
                : `${String(total)} ${total === 1 ? "client" : "clients"}`)}
          </p>
        </div>
        <NewLeadButton />
      </header>
      <Input
        type="search"
        aria-label="Search name, reference, email or phone"
        placeholder="Search name, reference, email or phone"
        className="w-80"
        value={search}
        onChange={(e) => {
          setSearch(e.target.value);
        }}
      />
      {clients.isError && (
        <p role="alert" className="text-destructive">
          Clients couldn&apos;t be loaded. Please refresh the page.
        </p>
      )}
      <div className="min-w-0">
        <AgGridReact<Client>
          theme={gridTheme}
          rowData={clients.data?.clients}
          loading={clients.isPending}
          columnDefs={COLUMNS}
          defaultColDef={{ sortable: true, resizable: true, suppressMovable: true }}
          getRowId={(p) => p.data.id}
          domLayout="autoHeight"
          suppressColumnVirtualisation
          quickFilterText={search}
          rowClass="cursor-pointer"
          onRowClicked={(e) => {
            const target = e.event?.target;
            if (target instanceof Element && target.closest("a")) return;
            if (e.data) void navigate(`/clients/${e.data.id}`);
          }}
          onModelUpdated={(e) => {
            setShown(e.api.getDisplayedRowCount());
          }}
        />
      </div>
    </div>
  );
}
