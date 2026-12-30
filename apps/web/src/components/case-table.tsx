/**
 * A compact list of cases (CLAUDE.md, Design): 40px rows, hairline row
 * lines, money right-aligned with lined-up digits, the stage bar. The last
 * column differs per list, so the caller supplies it.
 */
import type * as React from "react";
import { Link } from "react-router";

import type { CaseRow } from "@/api/types";
import { formatPence } from "@/lib/format";
import { MORTGAGE_TYPE_LABELS } from "@/lib/mortgage-types";

import { StageBar } from "./stage-bar";

type CaseTableProps<Row extends CaseRow> = {
  caption: string;
  rows: Row[];
  lastColumn: { header: string; cell: (row: Row) => React.ReactNode };
};

const th = "px-3 py-2 text-left text-xs font-medium text-muted-foreground";
const td = "h-10 border-t border-line px-3";

export function CaseTable<Row extends CaseRow>({ caption, rows, lastColumn }: CaseTableProps<Row>) {
  return (
    <div className="overflow-x-auto rounded-lg border bg-card">
      <table className="w-full min-w-[920px] border-separate border-spacing-0 text-[13px]">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-sidebar">
          <tr>
            <th scope="col" className={`${th} w-[24%]`}>
              Client
            </th>
            <th scope="col" className={`${th} w-[12%]`}>
              Type
            </th>
            <th scope="col" className={`${th} w-[20%]`}>
              Stage
            </th>
            <th scope="col" className={`${th} w-[13%]`}>
              Lender
            </th>
            <th scope="col" className={`${th} w-[11%] text-right`}>
              Loan
            </th>
            <th scope="col" className={`${th} w-[20%]`}>
              {lastColumn.header}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id} className="transition-colors duration-100 hover:bg-background">
              <th scope="row" className={`${td} text-left font-medium`}>
                <Link to={`/cases/${row.id}`} className="hover:text-primary hover:underline">
                  {row.client_name}
                </Link>{" "}
                <span className="font-mono text-xs font-normal text-muted-foreground">
                  {row.client_reference ?? "No ref"}
                </span>
              </th>
              <td className={td}>{MORTGAGE_TYPE_LABELS[row.mortgage_type]}</td>
              <td className={td}>
                <StageBar stage={row.stage} />
              </td>
              <td className={td}>{row.lender ?? <Empty />}</td>
              <td className={`${td} text-right tabular-nums`}>
                {row.loan_amount_pence === null ? <Empty /> : formatPence(row.loan_amount_pence)}
              </td>
              <td className={td}>{lastColumn.cell(row)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Empty() {
  return (
    <span className="text-placeholder">
      <span aria-hidden="true">–</span>
      <span className="sr-only">None</span>
    </span>
  );
}
