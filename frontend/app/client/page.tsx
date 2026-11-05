"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { ClientHealth } from "@/components/passport/ClientPanel";
import { Empty, Panel, Spinner } from "@/components/ui";
import { fmtDate } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { Notification, PassportView } from "@/lib/types";

export default function ClientHome() {
  const { data: mine } = useApi<PassportView[]>("/me/batteries", 20000);
  const { data: notes } = useApi<Notification[]>("/notifications", 20000);
  return (
    <AppShell requireRole="client">
      <div className="mx-auto max-w-xl space-y-5">
        <h1 className="cond text-5xl font-extrabold leading-none">My battery</h1>
        {(mine || []).filter((v) => v.stage?.code === "AWAITING_CLIENT").map((v) => (
          <Link key={`ask-${v.batteryPassportId}`} href={`/p/${v.batteryPassportId}`}
            className="block rounded-xl border-2 border-warn bg-warn-tint p-4 font-semibold text-ink">
            Your garage needs your answer about {v.batteryPassportId}. Open it to say yes or no.
          </Link>
        ))}
        {!mine ? <Spinner /> : mine.length === 0 ? <Panel><Empty title="No battery linked to your account" /></Panel> : mine.map((v) => (
          <div key={v.batteryPassportId} className="space-y-3">
            <Link href={`/p/${v.batteryPassportId}`} className="flex items-end justify-between rounded-xl border border-line bg-white p-5 hover:border-ink/40">
              <span>
                <span className="cond block text-4xl font-extrabold leading-none">{v.batteryPassportId}</span>
                <span className="mt-1 block text-sm text-muted">{v.model.name}</span>
              </span>
              <span className={v.status === "Waste" ? "font-bold text-bad" : "font-bold text-good"}>{v.stage?.label}</span>
            </Link>
            <ClientHealth view={v} />
          </div>
        ))}
        <Panel>
          <div className="border-b border-line px-5 py-4"><h2 className="semi-cond text-lg font-bold">Latest news</h2></div>
          {(notes || []).length === 0 ? <Empty title="Nothing new" /> : (
            <ul className="divide-y divide-line">
              {notes!.slice(0, 5).map((n) => (
                <li key={n.notificationId} className="px-5 py-3">
                  <p className="font-semibold">{n.title}</p>
                  <p className="text-sm text-muted">{n.message}</p>
                  <p className="mt-1 text-xs text-muted">{fmtDate(n.createdAt)}</p>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </AppShell>
  );
}
