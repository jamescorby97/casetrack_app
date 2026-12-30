/**
 * One case: who it's for, where it's got to, its figures, and its history.
 *
 * Rules (CLAUDE.md, Case rules), all enforced by the API; this page explains
 * them rather than re-implementing them:
 * - Stages can move forwards, skip or go back; no confirmation (decided),
 *   every move is in the history.
 * - The actual proc fee can only be entered once the case is complete.
 * - A not-proceeding case is read-only until it's reopened.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { Link, useParams } from "react-router";

import { $api } from "@/api/client";
import { errorMessage } from "@/api/errors";
import type { components } from "@/api/schema";
import type { Stage } from "@/api/types";
import { FormError } from "@/components/form-error";
import { NextContact } from "@/components/next-contact";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { selectClass, SelectField } from "@/components/ui/select";
import { householdName } from "@/lib/clients";
import { formatPence, formatUkDate, formatUkDateTime, ukToday } from "@/lib/format";
import { parsePounds, penceToInput } from "@/lib/money";
import { MORTGAGE_TYPE_LABELS } from "@/lib/mortgage-types";
import { NOT_PROCEEDING_LABELS } from "@/lib/not-proceeding";
import { nextStage, STAGES, stageLabel, stageNumber } from "@/lib/stages";
import { cn } from "@/lib/utils";

import { CaseFields } from "./case-fields";
import { caseBody, type CaseValues } from "./case-form";
import { Notes } from "./notes";

type CaseDetail = components["schemas"]["CaseDetailResponse"];
type Reason = components["schemas"]["NotProceedingReason"];

export function CasePage() {
  const { caseId = "" } = useParams();
  const theCase = $api.useQuery("get", "/api/cases/{case_id}", {
    params: { path: { case_id: caseId } },
  });
  const clientId = theCase.data?.client_id ?? "";
  const client = $api.useQuery(
    "get",
    "/api/clients/{client_id}",
    { params: { path: { client_id: clientId } } },
    { enabled: clientId !== "" },
  );

  if (theCase.isPending) return <p className="text-muted-foreground">Loading…</p>;
  if (!theCase.data) {
    return (
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Case not found</h1>
        <Link to="/pipeline" className="text-primary hover:underline">
          Back to the pipeline
        </Link>
      </div>
    );
  }
  const data = theCase.data;
  const name = client.data ? householdName(client.data) : "…";

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header className="flex flex-col gap-0.5">
        <p className="text-xs font-medium text-muted-foreground">
          <Link to={`/clients/${data.client_id}`} className="hover:underline">
            {name}
          </Link>
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">
          {name}{" "}
          {client.data?.client_reference && (
            <span className="font-mono text-sm font-normal text-muted-foreground">
              {client.data.client_reference}
            </span>
          )}
        </h1>
        <p className="text-muted-foreground">
          {MORTGAGE_TYPE_LABELS[data.mortgage_type]}
          {data.lender && ` · ${data.lender}`}
        </p>
      </header>

      <StagePanel theCase={data} />
      <Details theCase={data} />
      <Notes caseId={data.id} notes={data.notes} />
      <History theCase={data} />
    </div>
  );
}

// --- Stage, moves, not proceeding ---

function useCaseMutation<
  P extends
    | "/api/cases/{case_id}/stage"
    | "/api/cases/{case_id}/not-proceeding"
    | "/api/cases/{case_id}/reopen",
>(path: P) {
  const queryClient = useQueryClient();
  return $api.useMutation("post", path, {
    onSuccess: () => {
      // The case, and every list it appears in, may have changed.
      void queryClient.invalidateQueries();
    },
  });
}

function StagePanel({ theCase }: { theCase: CaseDetail }) {
  const move = useCaseMutation("/api/cases/{case_id}/stage");
  const reopen = useCaseMutation("/api/cases/{case_id}/reopen");
  const [droppingOut, setDroppingOut] = useState(false);
  const path = { case_id: theCase.id };
  const next = nextStage(theCase.stage);
  const closed = theCase.not_proceeding_reason !== null;

  function moveTo(stage: Stage) {
    move.mutate({ params: { path }, body: { stage } });
  }

  return (
    <section aria-label="Stage" className="flex flex-col gap-5 rounded-lg border bg-card px-6 py-5">
      {closed && theCase.not_proceeding_reason && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md bg-muted px-4 py-3"
        >
          <p>
            <strong className="font-semibold">
              Not proceeding · {NOT_PROCEEDING_LABELS[theCase.not_proceeding_reason]}
            </strong>{" "}
            <span className="text-muted-foreground">
              since {theCase.not_proceeding_at && formatUkDate(theCase.not_proceeding_at)}. This
              case is read-only until it&apos;s reopened.
            </span>
          </p>
          <Button
            variant="outline"
            size="sm"
            disabled={reopen.isPending}
            onClick={() => {
              reopen.mutate({ params: { path } });
            }}
          >
            Reopen case
          </Button>
        </div>
      )}

      <ol aria-label="Stages" className="grid grid-cols-8 gap-1">
        {STAGES.map((s) => {
          const reached = stageNumber(s.value) <= stageNumber(theCase.stage);
          const current = s.value === theCase.stage;
          return (
            <li
              key={s.value}
              aria-current={current ? "step" : undefined}
              className={cn(
                "border-t-[3px] pt-1.5 text-xs",
                current
                  ? "border-primary font-semibold text-primary"
                  : reached
                    ? "border-stage text-muted-foreground"
                    : "border-stage-track text-placeholder",
              )}
            >
              {s.label}
            </li>
          );
        })}
      </ol>

      {!closed && (
        <div className="flex flex-wrap items-center gap-2">
          {next && (
            <Button
              disabled={move.isPending}
              onClick={() => {
                moveTo(next);
              }}
            >
              Move to {stageLabel(next).toLowerCase()}
            </Button>
          )}
          <select
            aria-label="Move to another stage"
            className={selectClass}
            value=""
            disabled={move.isPending}
            onChange={(e) => {
              if (e.target.value) moveTo(e.target.value as Stage);
            }}
          >
            <option value="">Move to…</option>
            {STAGES.filter((s) => s.value !== theCase.stage).map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
          {!droppingOut && (
            <Button
              variant="outline"
              className="ml-auto"
              onClick={() => {
                setDroppingOut(true);
              }}
            >
              Mark not proceeding
            </Button>
          )}
        </div>
      )}
      <FormError message={errorMessage(move.error ?? reopen.error)} />
      {droppingOut && !closed && (
        <NotProceedingForm
          caseId={theCase.id}
          onDone={() => {
            setDroppingOut(false);
          }}
        />
      )}
    </section>
  );
}

function NotProceedingForm({ caseId, onDone }: { caseId: string; onDone: () => void }) {
  const markIt = useCaseMutation("/api/cases/{case_id}/not-proceeding");
  const [reason, setReason] = useState<Reason | "">("");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (reason === "") return;
    markIt.mutate(
      { params: { path: { case_id: caseId } }, body: { reason } },
      { onSuccess: onDone },
    );
  }

  return (
    <form
      onSubmit={submit}
      aria-label="Mark not proceeding"
      className="flex flex-wrap items-end gap-2 border-t border-line pt-4"
    >
      <div className="w-56">
        <SelectField
          label="Why isn't it proceeding?"
          required
          value={reason}
          onChange={(e) => {
            setReason(e.target.value as Reason | "");
          }}
        >
          <option value="" disabled>
            Choose…
          </option>
          {Object.entries(NOT_PROCEEDING_LABELS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </SelectField>
      </div>
      <Button type="submit" disabled={markIt.isPending}>
        Mark not proceeding
      </Button>
      <Button variant="outline" onClick={onDone}>
        Cancel
      </Button>
      <div className="basis-full">
        <FormError message={errorMessage(markIt.error)} />
      </div>
    </form>
  );
}

// --- Details ---

function Money({ pence }: { pence: number | null }) {
  return pence === null ? (
    <span className="text-placeholder">–</span>
  ) : (
    <span className="tabular-nums">{formatPence(pence)}</span>
  );
}

function Details({ theCase }: { theCase: CaseDetail }) {
  const [editing, setEditing] = useState(false);
  const closed = theCase.not_proceeding_reason !== null;
  const complete = theCase.stage === "complete";
  const items: [string, React.ReactNode][] = [
    ["Loan", <Money key="loan" pence={theCase.loan_amount_pence} />],
    ["Property value", <Money key="value" pence={theCase.property_value_pence} />],
    ["Expected proc fee", <Money key="expected" pence={theCase.expected_proc_fee_pence} />],
    [
      "Actual proc fee",
      complete ? (
        <Money key="actual" pence={theCase.actual_proc_fee_pence} />
      ) : (
        <span key="actual" className="text-placeholder">
          Once complete
        </span>
      ),
    ],
    ["Next contact", <NextContact key="next" theCase={theCase} today={ukToday(new Date())} />],
    ["Lender", theCase.lender ?? <span className="text-placeholder">–</span>],
  ];

  return (
    <section
      aria-labelledby="case-details"
      className="flex flex-col gap-4 rounded-lg border bg-card p-6"
    >
      <div className="flex items-center justify-between">
        <h2 id="case-details" className="text-sm font-semibold">
          Details
        </h2>
        {!editing && !closed && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setEditing(true);
            }}
          >
            Edit details
          </Button>
        )}
      </div>
      {editing ? (
        <EditCase
          theCase={theCase}
          onDone={() => {
            setEditing(false);
          }}
        />
      ) : (
        <dl className="grid grid-cols-3 gap-x-6 gap-y-4">
          {items.map(([label, value]) => (
            <div key={label}>
              <dt className="text-xs text-muted-foreground">{label}</dt>
              <dd className="mt-0.5 text-[15px] font-semibold">{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

function toValues(theCase: CaseDetail): CaseValues {
  return {
    mortgage_type: theCase.mortgage_type,
    lender: theCase.lender ?? "",
    loan: penceToInput(theCase.loan_amount_pence),
    property_value: penceToInput(theCase.property_value_pence),
    expected_fee: penceToInput(theCase.expected_proc_fee_pence),
    next_contact_date: theCase.next_contact_date ?? "",
  };
}

function EditCase({ theCase, onDone }: { theCase: CaseDetail; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState(toValues(theCase));
  const [actualFee, setActualFee] = useState(penceToInput(theCase.actual_proc_fee_pence));
  const [problem, setProblem] = useState<string | null>(null);
  const save = $api.useMutation("patch", "/api/cases/{case_id}");
  const complete = theCase.stage === "complete";

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = caseBody(values);
    if (!result.ok) {
      setProblem(result.message);
      return;
    }
    const actual = parsePounds(actualFee, "Actual proc fee");
    if (!actual.ok) {
      setProblem(actual.message);
      return;
    }
    setProblem(null);
    save.mutate(
      {
        params: { path: { case_id: theCase.id } },
        // Only complete cases may have an actual fee: leave it out otherwise.
        body: complete ? { ...result.body, actual_proc_fee_pence: actual.pence } : result.body,
      },
      {
        onSuccess: () => {
          void queryClient.invalidateQueries();
          onDone();
        },
      },
    );
  }

  return (
    <form onSubmit={submit} aria-label="Edit case" className="flex flex-col gap-4">
      <FormError message={problem ?? errorMessage(save.error)} />
      <CaseFields values={values} onChange={setValues} />
      <div className="grid grid-cols-2 gap-3">
        <Field
          label="Actual proc fee (£)"
          inputMode="decimal"
          disabled={!complete}
          hint={complete ? undefined : "Entered once the case is complete."}
          value={actualFee}
          onChange={(e) => {
            setActualFee(e.target.value);
          }}
        />
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending}>
          Save changes
        </Button>
        <Button variant="outline" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

// --- History ---

function History({ theCase }: { theCase: CaseDetail }) {
  // Newest first; the API sends oldest first.
  const events = [...theCase.stage_history].reverse();
  return (
    <section aria-labelledby="history" className="flex flex-col gap-3">
      <h2 id="history" className="text-sm font-semibold">
        Stage history
      </h2>
      <ol aria-labelledby="history" className="flex flex-col rounded-lg border bg-card">
        {events.map((event, i) => (
          <li
            key={`${event.changed_at}-${String(i)}`}
            className="flex justify-between gap-4 border-t border-line px-4 py-2.5 first:border-t-0"
          >
            <span>
              {event.from_stage === null ? (
                <>Case created at {stageLabel(event.to_stage).toLowerCase()}</>
              ) : (
                <>
                  Moved to <strong className="font-medium">{stageLabel(event.to_stage)}</strong>{" "}
                  <span className="text-muted-foreground">
                    from {stageLabel(event.from_stage).toLowerCase()}
                  </span>
                </>
              )}
            </span>
            <time dateTime={event.changed_at} className="text-muted-foreground tabular-nums">
              {formatUkDateTime(event.changed_at)}
            </time>
          </li>
        ))}
      </ol>
    </section>
  );
}
