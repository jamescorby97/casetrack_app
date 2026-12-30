/** The browser's own select box (accessible and keyboard-friendly), in our style. */
import { useId } from "react";
import type * as React from "react";

import { cn } from "@/lib/utils";

export const selectClass = cn(
  "h-8.5 rounded-sm border border-input bg-card px-2 text-[13px] text-foreground",
  "transition-colors duration-100 outline-none",
  "focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25",
);

/** A select with a visible label above it, like Field. */
export function SelectField({
  label,
  className,
  children,
  ...props
}: React.ComponentProps<"select"> & { label: string }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-[13px] font-medium">
        {label}
      </label>
      <select id={id} className={cn(selectClass, "w-full", className)} {...props}>
        {children}
      </select>
    </div>
  );
}
