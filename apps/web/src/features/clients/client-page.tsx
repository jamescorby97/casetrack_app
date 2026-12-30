/**
 * One client: their details (edited in place) and their cases, newest first,
 * with "Add case" for a later mortgage (e.g. a remortgage years on).
 */
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { Link, useLocation, useParams } from "react-router";

import { $api } from "@/api/client";
import type { components } from "@/api/schema";
import { errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { NextContact } from "@/components/next-contact";
import { StageBar } from "@/components/stage-bar";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { CaseFields } from "@/features/cases/case-fields";
import { caseBody, EMPTY_CASE, type CaseValues } from "@/features/cases/case-form";
import { householdName } from "@/lib/clients";
import { formatPence, ukToday } from "@/lib/format";
import { MORTGAGE_TYPE_LABELS } from "@/lib/mortgage-types";

import { ApplicantFields } from "./applicant-fields";
import { applicantBody, EMPTY_APPLICANT, type ApplicantValues } from "./applicant-form";

type Client = components["schemas"]["ClientResponse"];
type Applicant = components["schemas"]["ApplicantResponse"];
type Case = components["schemas"]["CaseResponse"];

export function ClientPage() {
  const { clientId = "" } = useParams();
  const handedOver = (useLocation().state as { message?: string } | null)?.message;
  const path = { params: { path: { client_id: clientId } } };
  const client = $api.useQuery("get", "/api/clients/{client_id}", path);
  const cases = $api.useQuery("get", "/api/clients/{client_id}/cases", path);

  if (client.isPending) return <p className="text-muted-foreground">Loading…</p>;
  if (!client.data) {
    return (
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-semibold tracking-tight">Client not found</h1>
        <p className="text-muted-foreground">
          <Link to="/clients" className="text-primary hover:underline">
            Back to clients
          </Link>
        </p>
      </div>
    );
  }

  return (
    <div className="flex max-w-5xl flex-col gap-6">
      <header>
        <p className="text-xs font-medium text-muted-foreground">
          <Link to="/clients" className="hover:underline">
            Clients
          </Link>
        </p>
        <h1 className="mt-0.5 text-2xl font-semibold tracking-tight">
          {householdName(client.data)}{" "}
          {client.data.client_reference && (
            <span className="font-mono text-sm font-normal text-muted-foreground">
              {client.data.client_reference}
            </span>
          )}
        </h1>
      </header>
      {handedOver && (
        <p
          role="status"
          className="rounded-md bg-attention-container px-3 py-2 text-[13px] text-attention"
        >
          {handedOver}
        </p>
      )}
      <ClientDetails client={client.data} />
      <ClientCases clientId={clientId} cases={cases.data?.cases} />
    </div>
  );
}

// --- Details ---

function toValues(applicant: Applicant): ApplicantValues {
  return {
    first_name: applicant.first_name,
    last_name: applicant.last_name,
    email: applicant.email ?? "",
    phone: applicant.phone ?? "",
  };
}

function ClientDetails({ client }: { client: Client }) {
  const [editing, setEditing] = useState(false);
  return (
    <section
      aria-labelledby="details"
      className="flex flex-col gap-3 rounded-lg border bg-card p-6"
    >
      <div className="flex items-center justify-between">
        <h2 id="details" className="text-sm font-semibold">
          Details
        </h2>
        {!editing && (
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
        <EditClient
          client={client}
          onDone={() => {
            setEditing(false);
          }}
        />
      ) : (
        <div className="grid grid-cols-2 gap-6">
          <ApplicantSummary title="First applicant" applicant={client.first_applicant} />
          {client.second_applicant && (
            <ApplicantSummary title="Second applicant" applicant={client.second_applicant} />
          )}
        </div>
      )}
    </section>
  );
}

function ApplicantSummary({ title, applicant }: { title: string; applicant: Applicant }) {
  return (
    <dl className="flex flex-col gap-1 text-[13px]">
      <dt className="text-xs text-muted-foreground">{title}</dt>
      <dd className="font-medium">
        {applicant.first_name} {applicant.last_name}
      </dd>
      <dd>
        {applicant.email ? (
          <a href={`mailto:${applicant.email}`} className="text-primary hover:underline">
            {applicant.email}
          </a>
        ) : (
          <span className="text-placeholder">No email</span>
        )}
      </dd>
      <dd>
        {applicant.phone ? (
          <a href={`tel:${applicant.phone}`} className="hover:underline">
            {applicant.phone}
          </a>
        ) : (
          <span className="text-placeholder">No phone</span>
        )}
      </dd>
    </dl>
  );
}

function EditClient({ client, onDone }: { client: Client; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [first, setFirst] = useState(toValues(client.first_applicant));
  const [second, setSecond] = useState<ApplicantValues | null>(
    client.second_applicant ? toValues(client.second_applicant) : null,
  );
  const [reference, setReference] = useState(client.client_reference ?? "");
  const save = $api.useMutation("patch", "/api/clients/{client_id}");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    save.mutate(
      {
        params: { path: { client_id: client.id } },
        body: {
          client_reference: reference.trim() || null,
          first_applicant: applicantBody(first),
          second_applicant: second ? applicantBody(second) : null,
        },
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
    <form onSubmit={submit} className="flex flex-col gap-5">
      <FormError message={errorMessage(save.error)} />
      <ApplicantFields legend="First applicant" values={first} onChange={setFirst} />
      {second ? (
        <div className="flex flex-col gap-2">
          <ApplicantFields legend="Second applicant" values={second} onChange={setSecond} />
          <Button
            variant="link"
            className="self-start"
            onClick={() => {
              setSecond(null);
            }}
          >
            Remove second applicant
          </Button>
        </div>
      ) : (
        <Button
          variant="outline"
          size="sm"
          className="self-start"
          onClick={() => {
            setSecond(EMPTY_APPLICANT);
          }}
        >
          Add a second applicant
        </Button>
      )}
      <div className="max-w-xs">
        <Field
          label="Client reference"
          hint="From Finplan, e.g. CLA000123. Optional."
          maxLength={32}
          className="font-mono uppercase"
          value={reference}
          onChange={(e) => {
            setReference(e.target.value);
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

// --- Cases ---

const th = "px-3 py-2 text-left text-xs font-medium text-muted-foreground";
const td = "h-10 border-t border-line px-3";

function ClientCases({ clientId, cases }: { clientId: string; cases: Case[] | undefined }) {
  const [adding, setAdding] = useState(false);
  const today = ukToday(new Date());
  return (
    <section aria-labelledby="cases" className="flex flex-col gap-3">
      <div className="flex items-center justify-between">
        <h2 id="cases" className="text-sm font-semibold">
          Cases{" "}
          {cases && <span className="font-normal text-muted-foreground">· {cases.length}</span>}
        </h2>
        {!adding && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setAdding(true);
            }}
          >
            Add case
          </Button>
        )}
      </div>
      {adding && (
        <AddCase
          clientId={clientId}
          onDone={() => {
            setAdding(false);
          }}
        />
      )}
      {cases && cases.length === 0 && !adding && (
        <p className="rounded-lg border bg-card px-6 py-6 text-muted-foreground">No cases yet.</p>
      )}
      {cases && cases.length > 0 && (
        <div className="overflow-x-auto rounded-lg border bg-card">
          <table className="w-full min-w-[760px] border-separate border-spacing-0 text-[13px]">
            <caption className="sr-only">This client&apos;s cases, newest first</caption>
            <thead className="bg-sidebar">
              <tr>
                <th scope="col" className={`${th} w-[18%]`}>
                  Case
                </th>
                <th scope="col" className={`${th} w-[24%]`}>
                  Stage
                </th>
                <th scope="col" className={`${th} w-[16%]`}>
                  Lender
                </th>
                <th scope="col" className={`${th} w-[14%] text-right`}>
                  Loan
                </th>
                <th scope="col" className={`${th} w-[28%]`}>
                  Next contact
                </th>
              </tr>
            </thead>
            <tbody>
              {cases.map((c) => (
                <tr key={c.id} className={c.not_proceeding_reason ? "text-muted-foreground" : ""}>
                  <th scope="row" className={`${td} text-left font-medium`}>
                    <Link to={`/cases/${c.id}`} className="hover:text-primary hover:underline">
                      {MORTGAGE_TYPE_LABELS[c.mortgage_type]}
                    </Link>
                  </th>
                  <td className={td}>
                    <StageBar stage={c.stage} />
                  </td>
                  <td className={td}>{c.lender ?? <span className="text-placeholder">–</span>}</td>
                  <td className={`${td} text-right tabular-nums`}>
                    {c.loan_amount_pence === null ? (
                      <span className="text-placeholder">–</span>
                    ) : (
                      formatPence(c.loan_amount_pence)
                    )}
                  </td>
                  <td className={td}>
                    <NextContact theCase={c} today={today} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AddCase({ clientId, onDone }: { clientId: string; onDone: () => void }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState<CaseValues>(EMPTY_CASE);
  const [problem, setProblem] = useState<string | null>(null);
  const add = $api.useMutation("post", "/api/clients/{client_id}/cases");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const result = caseBody(values);
    if (!result.ok) {
      setProblem(result.message);
      return;
    }
    setProblem(null);
    add.mutate(
      { params: { path: { client_id: clientId } }, body: result.body },
      {
        onSuccess: () => {
          void queryClient.invalidateQueries();
          onDone();
        },
      },
    );
  }

  return (
    <form
      onSubmit={submit}
      aria-label="Add case"
      className="flex flex-col gap-4 rounded-lg border bg-card p-6"
    >
      <FormError message={problem ?? errorMessage(add.error)} />
      <CaseFields values={values} onChange={setValues} />
      <div className="flex gap-2">
        <Button type="submit" disabled={add.isPending}>
          Add case
        </Button>
        <Button variant="outline" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
