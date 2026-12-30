import type * as React from "react";

import { Field } from "@/components/ui/field";

/** The 6-digit code from the authenticator app. Phones offer the numeric keypad. */
export function CodeField(props: Omit<React.ComponentProps<typeof Field>, "label">) {
  return (
    <Field
      label="6-digit code"
      inputMode="numeric"
      autoComplete="one-time-code"
      required
      maxLength={32}
      className="font-mono tracking-[0.2em]"
      {...props}
    />
  );
}
