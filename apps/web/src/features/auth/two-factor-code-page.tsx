/**
 * Every login after the password: a code from the app, or a recovery code
 * if the phone is lost. A 401 here means the session has ended (5 wrong
 * codes, or it expired), so we go back to the login page with the message.
 */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";
import { useNavigate } from "react-router";

import { fetchClient } from "@/api/client";
import { ApiError, errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";

import { AuthLayout } from "./auth-layout";
import { CodeField } from "./code-field";

// These call fetchClient directly (not $api) to see the HTTP status.
async function verifyCode(code: string): Promise<null> {
  const { error, response } = await fetchClient.POST("/api/auth/2fa/verify", { body: { code } });
  if (!response.ok) throw new ApiError(response.status, error);
  return null;
}

async function submitRecoveryCode(code: string): Promise<number> {
  const { data, error, response } = await fetchClient.POST("/api/auth/2fa/recover", {
    body: { code },
  });
  if (!data) throw new ApiError(response.status, error);
  return data.remaining_recovery_codes;
}

export function TwoFactorCodePage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [code, setCode] = useState("");

  function sessionEnded(error: Error) {
    if (error instanceof ApiError && error.status === 401) {
      void navigate("/login", { state: { message: error.message } });
    }
  }
  function enterApp() {
    queryClient.clear();
    void navigate("/");
  }

  const verify = useMutation({
    mutationFn: verifyCode,
    onError: sessionEnded,
    onSuccess: enterApp,
  });
  const recover = useMutation({ mutationFn: submitRecoveryCode, onError: sessionEnded });
  const attempt = recoveryMode ? recover : verify;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    attempt.mutate(code);
  }

  if (recover.data !== undefined) {
    const remaining = recover.data;
    return (
      <AuthLayout title="You're logged in">
        <div className="flex flex-col gap-4">
          <p>
            That recovery code has now been used.{" "}
            <strong className="font-semibold">
              You have {remaining} {remaining === 1 ? "code" : "codes"} left.
            </strong>
          </p>
          {remaining <= 3 && (
            <p className="rounded-md bg-attention-container px-3 py-2 text-[13px] text-attention">
              Running low. If you&apos;ve lost your phone, ask for your two-factor authentication to
              be reset.
            </p>
          )}
          <Button onClick={enterApp}>Continue to Casetrack</Button>
        </div>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout
      title="Enter your code"
      intro={
        recoveryMode
          ? "Enter one of the recovery codes you saved when you set up your account."
          : "Open your authenticator app and enter the 6-digit code for Casetrack."
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={errorMessage(attempt.error)} />
        {recoveryMode ? (
          <Field
            label="Recovery code"
            autoComplete="off"
            required
            maxLength={32}
            className="font-mono"
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
            }}
          />
        ) : (
          <CodeField
            autoFocus
            value={code}
            onChange={(e) => {
              setCode(e.target.value);
            }}
          />
        )}
        <Button type="submit" disabled={attempt.isPending}>
          {recoveryMode ? "Use recovery code" : "Log in"}
        </Button>
        <Button
          variant="link"
          className="self-start"
          onClick={() => {
            setRecoveryMode(!recoveryMode);
            setCode("");
            verify.reset();
            recover.reset();
          }}
        >
          {recoveryMode ? "Use a code from my app instead" : "Lost your phone? Use a recovery code"}
        </Button>
      </form>
    </AuthLayout>
  );
}
