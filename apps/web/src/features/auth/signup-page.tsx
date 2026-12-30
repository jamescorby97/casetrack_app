/**
 * Sign up as an adviser: name, email, password. No firm questions: the API
 * gives each adviser their own firm, and firms join advisers up later by
 * invite (CLAUDE.md, Sign-up). Then straight on to 2FA setup.
 */
import { useState, type SubmitEvent } from "react";
import { Link, useNavigate } from "react-router";

import { $api } from "@/api/client";
import { errorMessage } from "@/api/errors";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";

import { AuthLayout } from "./auth-layout";
import { nextStepPath } from "./flow";

export function SignupPage() {
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const signup = $api.useMutation("post", "/api/auth/signup");
  const login = $api.useMutation("post", "/api/auth/login");
  const pending = signup.isPending || login.isPending;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    signup.mutate(
      { body: { full_name: fullName, email, password } },
      {
        // Log straight in with what they just typed (decided: no retyping).
        onSuccess: () => {
          login.mutate(
            { body: { email, password } },
            { onSuccess: (data) => void navigate(nextStepPath(data.two_factor)) },
          );
        },
      },
    );
  }

  return (
    <AuthLayout title="Create your account" intro="For mortgage advisers. Takes a minute.">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={errorMessage(signup.error ?? login.error)} />
        <Field
          label="Full name"
          autoComplete="name"
          required
          maxLength={200}
          value={fullName}
          onChange={(e) => {
            setFullName(e.target.value);
          }}
        />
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
          autoComplete="new-password"
          required
          minLength={12}
          maxLength={128}
          hint="At least 12 characters. A few random words works well."
          value={password}
          onChange={(e) => {
            setPassword(e.target.value);
          }}
        />
        <Button type="submit" disabled={pending}>
          {pending ? "Creating account…" : "Create account"}
        </Button>
        <p className="text-[13px] text-muted-foreground">
          Already have an account?{" "}
          <Link to="/login" className="font-medium text-primary hover:underline">
            Log in
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
