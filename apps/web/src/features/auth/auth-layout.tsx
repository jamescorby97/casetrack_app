/** The frame for the logged-out screens: logo, a heading, one card. */
import type * as React from "react";

import { Logo } from "@/components/logo";

export function AuthLayout({
  title,
  intro,
  children,
}: {
  title: string;
  intro?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center px-4 pt-[12vh] pb-12">
      <div className="flex w-full max-w-sm flex-col gap-6">
        <Logo />
        <div className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          {intro && <p className="text-muted-foreground">{intro}</p>}
        </div>
        <div className="rounded-lg border bg-card p-6">{children}</div>
      </div>
    </main>
  );
}
