/**
 * First login: link an authenticator app, confirm one code, then save the
 * recovery codes. The QR code is drawn here in the browser: the secret is
 * never sent to any other service.
 */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useState, type SubmitEvent } from "react";
import { Navigate, useNavigate } from "react-router";

import { $api, fetchClient } from "@/api/client";
import { ApiError, errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";

import { AuthLayout } from "./auth-layout";
import { CodeField } from "./code-field";
import { groupInFours } from "./flow";
import { RecoveryCodes } from "./recovery-codes";

/**
 * Each call makes a NEW secret on the server and replaces the last (safer:
 * nobody can know it in advance). So the page must ask exactly once, and must
 * never cancel a request it has sent: a cancelled request still reaches the
 * server, which would then hold a different secret from the one on screen.
 * Hence this hand-written query, without the cancel signal the generated hook
 * passes, shared even when React mounts the page twice in development.
 */
async function startSetup() {
  const { data, error, response } = await fetchClient.POST("/api/auth/2fa/setup");
  if (!data) throw new ApiError(response.status, error);
  return data;
}

export function TwoFactorSetupPage() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");

  const setup = useQuery({
    queryKey: ["2fa-setup"],
    queryFn: startSetup,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const confirm = $api.useMutation("post", "/api/auth/2fa/confirm");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    confirm.mutate({ body: { code } });
  }

  function finish() {
    queryClient.clear(); // forget the setup secret and any stale "not logged in"
    void navigate("/");
  }

  if (confirm.data) {
    return (
      <AuthLayout title="Save your recovery codes">
        <RecoveryCodes codes={confirm.data.recovery_codes} onDone={finish} />
      </AuthLayout>
    );
  }

  // No password login (e.g. opened this page directly): start at login.
  if (setup.isError) return <Navigate to="/login" replace />;

  return (
    <AuthLayout
      title="Set up two-factor authentication"
      intro="Every login needs a code from an authenticator app on your phone, such as Microsoft Authenticator or Google Authenticator."
    >
      <form onSubmit={submit} className="flex flex-col gap-4">
        <ol className="flex list-decimal flex-col gap-1 pl-5 text-[13px]">
          <li>Open your authenticator app and add an account.</li>
          <li>Scan this QR code.</li>
          <li>Enter the 6-digit code the app shows.</li>
        </ol>
        <div className="flex justify-center rounded-md border bg-card p-4">
          {setup.data ? (
            <QRCodeSVG
              value={setup.data.setup_uri}
              size={168}
              fgColor="#191c19"
              title="QR code for your authenticator app"
            />
          ) : (
            <div
              className="size-42 animate-pulse rounded-sm bg-muted"
              aria-label="Loading QR code"
            />
          )}
        </div>
        {setup.data && (
          <p className="text-xs text-muted-foreground">
            Can&apos;t scan it? Enter this key in the app instead:{" "}
            <span data-testid="totp-key" className="font-mono text-foreground">
              {groupInFours(setup.data.secret)}
            </span>
          </p>
        )}
        <FormError message={errorMessage(confirm.error)} />
        <CodeField
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
          }}
        />
        <Button type="submit" disabled={!setup.data || confirm.isPending}>
          Confirm code
        </Button>
      </form>
    </AuthLayout>
  );
}
