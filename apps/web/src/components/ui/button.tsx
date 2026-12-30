/**
 * Button, from shadcn/ui, restyled to our design (CLAUDE.md, Design):
 * 34px tall, 6px corners, borders not shadows, 100ms colour changes.
 *
 * Labels are verb + object in sentence case: "Add case", never "Submit".
 */
import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type * as React from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  [
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-md border font-medium whitespace-nowrap",
    "transition-colors duration-100 ease-out outline-none",
    "focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
    "disabled:pointer-events-none disabled:opacity-50",
    "[&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  ],
  {
    variants: {
      variant: {
        // The one main action on a screen.
        default: "border-primary bg-primary text-primary-foreground hover:bg-primary/90",
        // Everything else.
        outline: "border-input bg-card text-foreground hover:bg-accent",
        ghost: "border-transparent text-foreground hover:bg-accent",
        // Actions that can't easily be undone (none yet in version 1).
        destructive: "border-destructive bg-card text-destructive hover:bg-destructive-container",
        link: "h-auto border-transparent px-0 text-primary underline-offset-4 hover:underline",
      },
      size: {
        default: "h-8.5 px-3.5 text-[13px]",
        sm: "h-7 px-2.5 text-xs",
        icon: "size-8.5",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

type ButtonProps = React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    /** Render the child (e.g. a link) with button styles, instead of a <button>. */
    asChild?: boolean;
  };

function Button({ className, variant, size, asChild = false, type, ...props }: ButtonProps) {
  const Comp = asChild ? Slot.Root : "button";
  return (
    <Comp
      data-slot="button"
      // A plain <button> inside a form submits it by default; make that explicit.
      type={asChild ? undefined : (type ?? "button")}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    />
  );
}

export { Button, buttonVariants };
