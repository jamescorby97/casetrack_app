/**
 * A labelled form field: label, input, an optional hint underneath. The
 * label is tied to the input by id, so clicking it focuses the input and
 * screen readers announce it.
 */
import { useId } from "react";
import type * as React from "react";

import { Input } from "./input";

type FieldProps = React.ComponentProps<typeof Input> & {
  label: string;
  hint?: string;
};

export function Field({ label, hint, id, ...inputProps }: FieldProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const hintId = `${inputId}-hint`;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={inputId} className="text-[13px] font-medium">
        {label}
      </label>
      <Input id={inputId} aria-describedby={hint ? hintId : undefined} {...inputProps} />
      {hint && (
        <p id={hintId} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
    </div>
  );
}
