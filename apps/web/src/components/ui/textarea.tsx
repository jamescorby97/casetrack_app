/** Multi-line text input, styled like Input. */
import type * as React from "react";

import { cn } from "@/lib/utils";

function Textarea({ className, ...props }: React.ComponentProps<"textarea">) {
  return (
    <textarea
      data-slot="textarea"
      className={cn(
        "min-h-20 w-full rounded-sm border border-input bg-card px-2.5 py-2 text-sm text-foreground",
        "transition-colors duration-100 ease-out outline-none",
        "focus-visible:border-ring focus-visible:ring-2 focus-visible:ring-ring/25",
        "disabled:opacity-50",
        className,
      )}
      {...props}
    />
  );
}

export { Textarea };
