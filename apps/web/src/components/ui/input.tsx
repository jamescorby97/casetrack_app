/** Text input, styled to our design: 34px tall, 4px corners, green focus ring. */
import type * as React from "react";

import { cn } from "@/lib/utils";

function Input({ className, ...props }: React.ComponentProps<"input">) {
  return (
    <input
      data-slot="input"
      className={cn(
        "h-8.5 w-full min-w-0 rounded-sm border border-input bg-card px-2.5 text-sm text-foreground",
        "transition-colors duration-100 ease-out outline-none",
        "focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25",
        "disabled:opacity-50 aria-invalid:border-destructive",
        className,
      )}
      {...props}
    />
  );
}

export { Input };
