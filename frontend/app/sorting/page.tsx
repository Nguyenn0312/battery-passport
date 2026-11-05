"use client";

import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { BatteryTable } from "@/components/BatteryTable";
import { Empty, Panel, PanelHead, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { fmtDate } from "@/lib/format";
import { useApi } from "@/lib/hooks";
import type { BatteryRow, Transfer } from "@/lib/types";

export default function SortingHome() {
  const { user } = useAuth();
  const { data: rows } = useApi<BatteryRow[]>("/batteries", 15000);
  const { data: transfers } = useApi<Transfer[]>("/transfers", 15000);
  const incoming = (transfers || []).filter((t) => t.state === "IN_TRANSFER");
  const held = (rows || []).filter((r) => r.locationType === "SORTING_CENTRE");
  const todo = held.filter((r) => !r.decision);
  return (
    <AppShell requireRole="sorting">
      <h1 className="cond text-5xl font-extrabold leading-none">{user?.orgName || "Sorting centre"}</h1>
      <p className="mb-6 mt-2 text-muted">{incoming.length} incoming, {todo.length} waiting for a decision, {held.length - todo.length} decided.</p>
      <div className="space-y-5">
        <Panel>
          <PanelHead title="Incoming" hint="Scan the label at reception to check the Waste status." />
          {incoming.length === 0 ? <Empty title="No battery on its way" /> : (
            <ul className="divide-y divide-line">
              {incoming.map((t) => (
                <li key={t.transferId}><Link href={`/p/${t.batteryPassportId}`} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 hover:bg-paper/60">
                  <span className="cond text-xl font-bold">{t.batteryPassportId}</span>
                  <span className="text-sm text-muted">from {t.fromName}, sent {fmtDate(t.createdAt)}</span>
                </Link></li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel>
          <PanelHead title="At the centre" />
          {rows ? <BatteryTable rows={held} columns={["soce", "inspected", "decision"]} empty="No battery at the centre" /> : <Spinner />}
        </Panel>
      </div>
    </AppShell>
  );
}
