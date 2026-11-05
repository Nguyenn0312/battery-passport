"use client";

import clsx from "clsx";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { Button, Empty, Panel, PanelHead, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Notification } from "@/lib/types";

export default function NotificationsPage() {
  const { data, reload } = useApi<Notification[]>("/notifications", 15000);
  const readAll = async () => { await api("/notifications/read-all", { method: "POST" }); reload(); };
  const open = async (n: Notification) => { if (!n.read) await api(`/notifications/${n.notificationId}/read`, { method: "POST" }); };
  return (
    <AppShell requireRole={["owner", "garage", "client", "sorting"]}>
      <div className="mx-auto max-w-2xl">
        <Panel>
          <PanelHead title="Notifications" right={<Button variant="secondary" size="sm" onClick={readAll}>Mark all as read</Button>} />
          {!data ? <Spinner /> : data.length === 0 ? <Empty title="No notification yet" /> : (
            <ul className="divide-y divide-line">
              {data.map((n) => (
                <li key={n.notificationId}>
                  <Link href={n.batteryPassportId ? `/p/${n.batteryPassportId}` : "#"} onClick={() => open(n)}
                    className={clsx("flex gap-3 px-5 py-3 hover:bg-paper/60", !n.read && "bg-cell-tint/40")}>
                    <span className={clsx("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.read ? "bg-line" : "bg-cell")} aria-hidden />
                    <span>
                      <span className="block font-semibold">{n.title}</span>
                      <span className="block text-sm text-muted">{n.message}</span>
                      <span className="mt-1 block text-xs text-muted">{fmtDate(n.createdAt)}</span>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </AppShell>
  );
}
