import { useState, type SubmitEvent } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router";

import { $api } from "@/api/client";
import { errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";

import { AuthLayout } from "./auth-layout";
import { nextStepPath, SESSION_ENDED_MESSAGE } from "./flow";

export function LoginPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  // A message handed over by another screen, e.g. after too many wrong codes.
  const handedOver = (useLocation().state as { message?: string } | null)?.message;
  const notice = handedOver ?? (searchParams.has("ended") ? SESSION_ENDED_MESSAGE : null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = $api.useMutation("post", "/api/auth/login");

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    login.mutate(
      { body: { email, password } },
      { onSuccess: (data) => void navigate(nextStepPath(data.two_factor)) },
    );
  }

  return (
    <AuthLayout title="Log in">
      <form onSubmit={submit} className="flex flex-col gap-4">
        {notice && !login.error && (
          <p role="status" className="text-[13px] text-muted-foreground">
            {notice}
          </p>
        )}
        <FormError message={errorMessage(login.error)} />
        <Field
          label="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => {
            setEmail(e.target.value);
          }}
        />
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
          }}
        />
        <Button type="submit" disabled={login.isPending}>
          {login.isPending ? "Logging in…" : "Log in"}
        </Button>
        <p className="text-[13px] text-muted-foreground">
          New to Casetrack?{" "}
          <Link to="/signup" className="font-medium text-primary hover:underline">
            Create an account
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
