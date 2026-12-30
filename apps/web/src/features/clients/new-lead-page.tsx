/**
 * A new enquiry: the client (one or two applicants) and their first case,
 * in one form. Saved as two requests, client then case. If the case were
 * refused after the client was saved, we go to the client's page to add it
 * there (a client without a case is valid).
 */
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { fetchClient } from "@/api/client";
import { errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { CaseFields } from "@/features/cases/case-fields";
import { caseBody, EMPTY_CASE, type CaseValues } from "@/features/cases/case-form";

import { ApplicantFields } from "./applicant-fields";
import { applicantBody, EMPTY_APPLICANT, type ApplicantValues } from "./applicant-form";

export function NewLeadPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [first, setFirst] = useState<ApplicantValues>(EMPTY_APPLICANT);
  const [second, setSecond] = useState<ApplicantValues | null>(null);
  const [reference, setReference] = useState("");
  const [caseValues, setCaseValues] = useState<CaseValues>(EMPTY_CASE);
  const [problem, setProblem] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const theCase = caseBody(caseValues);
    if (!theCase.ok) {
      setProblem(theCase.message);
      return;
    }
    setProblem(null);
    setSaving(true);
    try {
      const client = await fetchClient.POST("/api/clients", {
        body: {
          client_reference: reference.trim() || null,
          first_applicant: applicantBody(first),
          second_applicant: second ? applicantBody(second) : null,
        },
      });
      if (!client.data) {
        setProblem(errorMessage(client.error));
        return;
      }
      const clientId = client.data.id;
      const created = await fetchClient.POST("/api/clients/{client_id}/cases", {
        params: { path: { client_id: clientId } },
        body: theCase.body,
      });
      await queryClient.invalidateQueries();
      void navigate(`/clients/${clientId}`, {
        state: created.data
          ? undefined
          : {
              message: `The client was saved, but not the case: ${errorMessage(created.error) ?? ""} Add it below.`,
            },
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">New lead</h1>
        <p className="text-muted-foreground">The client and their first case.</p>
      </header>
      <form
        onSubmit={(e) => void submit(e)}
        className="flex flex-col gap-6 rounded-lg border bg-card p-6"
      >
        <FormError message={problem} />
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
        <div className="flex flex-col gap-3 border-t border-line pt-6">
          <h2 className="text-sm font-semibold">First case</h2>
          <CaseFields values={caseValues} onChange={setCaseValues} />
        </div>
        <div className="flex gap-2 border-t border-line pt-6">
          <Button type="submit" disabled={saving}>
            {saving ? "Creating lead…" : "Create lead"}
          </Button>
          <Button
            variant="outline"
            onClick={() => {
              void navigate(-1);
            }}
          >
            Cancel
          </Button>
        </div>
      </form>
    </div>
  );
}
