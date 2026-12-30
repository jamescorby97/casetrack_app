/**
 * The logged-in frame: side bar and the page beside it. Only shown once the
 * API confirms a fully logged-in session (/api/auth/me); otherwise it sends
 * the adviser to the login page.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Navigate, NavLink, Outlet, useNavigate } from "react-router";

import { $api } from "@/api/client";
import { Logo } from "@/components/logo";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV = [
  { to: "/needs-action", label: "Needs action", showsCount: true },
  { to: "/pipeline", label: "Pipeline", showsCount: false },
  { to: "/clients", label: "Clients", showsCount: false },
];

export function AppShell() {
  const me = $api.useQuery("get", "/api/auth/me", {}, { retry: false });
  // The same request as the Needs action page, so it's fetched once and shared.
  const needsAction = $api.useQuery("get", "/api/cases/needs-action", {}, { enabled: !!me.data });
  const count = needsAction.data
    ? needsAction.data.due.length + needsAction.data.no_next_contact.length
    : 0;
  const logout = $api.useMutation("post", "/api/auth/logout");
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  if (me.isPending) return null; // a blank moment rather than a flash of the wrong screen
  if (!me.data) return <Navigate to="/login" replace />;

  function logOut() {
    logout.mutate(
      {},
      {
        onSettled: () => {
          queryClient.clear();
          void navigate("/login");
        },
      },
    );
  }

  return (
    <div className="flex min-h-screen flex-wrap">
      <nav
        aria-label="Main"
        className="flex flex-[0_0_220px] flex-col gap-1 border-r bg-sidebar px-3 py-4"
      >
        <div className="px-2 pt-1 pb-4">
          <Logo />
        </div>
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              cn(
                "flex items-center justify-between rounded-md border px-2 py-2 text-[13px] transition-colors duration-100",
                isActive
                  ? "border-border bg-card font-medium text-primary"
                  : "border-transparent text-muted-foreground hover:bg-card/60 hover:text-foreground",
              )
            }
          >
            {item.label}
            {item.showsCount && count > 0 && (
              <span className="rounded-sm bg-attention-container px-1.5 text-xs text-attention tabular-nums">
                {count}
                <span className="sr-only"> cases</span>
              </span>
            )}
          </NavLink>
        ))}
        <div className="flex-1" />
        <div className="flex flex-col gap-2 border-t px-2 pt-3 text-xs text-muted-foreground">
          <span className="font-medium text-foreground">{me.data.full_name}</span>
          <Button variant="outline" size="sm" className="self-start" onClick={logOut}>
            Log out
          </Button>
        </div>
      </nav>
      <main className="min-w-0 flex-[999_1_560px] px-8 pt-6 pb-10">
        <Outlet />
      </main>
    </div>
  );
}
