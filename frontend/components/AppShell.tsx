"use client";

import clsx from "clsx";
import { Bell, LogOut } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { Notification, Role } from "@/lib/types";

const NAV: Record<Role, { href: string; label: string }[]> = {
  owner: [{ href: "/owner", label: "Batteries" }],
  garage: [{ href: "/garage", label: "Workshop" }, { href: "/scan", label: "Scan" }],
  client: [{ href: "/client", label: "My battery" }],
  sorting: [{ href: "/sorting", label: "Centre" }, { href: "/scan", label: "Scan" },
    { href: "/sorting/criteria", label: "Criteria" }, { href: "/sorting/demand", label: "Market demand" }],
};

const ROLE_NAME: Record<Role, string> = { owner: "Passport owner", garage: "Garage", client: "Client", sorting: "Sorting centre" };

export function Brand() {
  return (
    <Link href="/" className="flex items-center gap-2" aria-label="Battery Passport home">
      <svg width="30" height="20" viewBox="0 0 30 20" aria-hidden>
        <rect x="1" y="1" width="25" height="18" rx="3.5" fill="none" stroke="currentColor" strokeWidth="2" />
        <rect x="26.5" y="6.5" width="3" height="7" rx="1" fill="currentColor" />
        {[0, 1, 2, 3, 4].map((i) => <rect key={i} x={4 + i * 4.3} y="4" width="3.2" height="12" rx="1" fill={i === 2 ? "#C92A2A" : "#0B7A75"} />)}
      </svg>
      <span className="cond text-xl font-bold tracking-tight">Battery Passport</span>
    </Link>
  );
}

export function AppShell({ children, requireRole }: { children: React.ReactNode; requireRole?: Role | Role[] }) {
  const { user, ready, logout } = useAuth();
  const router = useRouter();
  const path = usePathname();
  const { data: notes } = useApi<Notification[]>(user ? "/notifications" : null, 20000);
  const unread = (notes || []).filter((n) => !n.read).length;

  const allowed = !requireRole || (user && (Array.isArray(requireRole) ? requireRole : [requireRole]).includes(user.role));
  useEffect(() => {
    if (ready && requireRole && !user) router.replace(`/login?next=${encodeURIComponent(path)}`);
  }, [ready, requireRole, user, router, path]);

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-line bg-white/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-4 px-4">
          <Brand />
          {user && (
            <nav className="hidden items-center gap-1 md:flex" aria-label="Main">
              {NAV[user.role].map((n) => (
                <Link key={n.href} href={n.href}
                  className={clsx("rounded-md px-3 py-1.5 text-sm font-semibold",
                    path === n.href ? "bg-paper text-ink" : "text-muted hover:text-ink")}>{n.label}</Link>
              ))}
            </nav>
          )}
          <div className="ml-auto flex items-center gap-2">
            {user ? (
              <>
                <Link href="/notifications" className="relative rounded-md p-2 hover:bg-paper" aria-label={`Notifications, ${unread} unread`}>
                  <Bell className="h-5 w-5" />
                  {unread > 0 && <span className="absolute right-0.5 top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-bad px-1 text-[10px] font-bold text-white">{unread}</span>}
                </Link>
                <div className="hidden text-right leading-tight sm:block">
                  <div className="text-sm font-semibold">{user.displayName}</div>
                  <div className="text-xs text-muted">{ROLE_NAME[user.role]}{user.orgName ? `, ${user.orgName}` : ""}</div>
                </div>
                <button onClick={() => { logout(); router.push("/login"); }} className="rounded-md p-2 text-muted hover:bg-paper hover:text-ink" aria-label="Log out">
                  <LogOut className="h-5 w-5" />
                </button>
              </>
            ) : (
              <Link href={`/login?next=${encodeURIComponent(path)}`} className="rounded-lg bg-ink px-3 py-1.5 text-sm font-semibold text-white">Log in</Link>
            )}
          </div>
        </div>
        {user && (
          <nav className="flex gap-1 overflow-x-auto border-t border-line px-3 py-1.5 md:hidden" aria-label="Main mobile">
            {NAV[user.role].map((n) => (
              <Link key={n.href} href={n.href}
                className={clsx("whitespace-nowrap rounded-md px-3 py-1 text-sm font-semibold", path === n.href ? "bg-paper text-ink" : "text-muted")}>{n.label}</Link>
            ))}
          </nav>
        )}
      </header>
      <main className="mx-auto max-w-7xl px-4 py-6">
        {requireRole && ready && user && !allowed ? (
          <p className="rounded-lg border border-line bg-white p-6">This page is for another role. You are logged in as {ROLE_NAME[user.role]}.</p>
        ) : requireRole && (!ready || !user) ? null : children}
      </main>
    </div>
  );
}
