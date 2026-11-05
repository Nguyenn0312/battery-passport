"use client";

import { AppShell } from "@/components/AppShell";
import { BatteryTable } from "@/components/BatteryTable";
import { Scanner } from "@/components/Scanner";
import { Panel, PanelHead, Spinner } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";
import type { BatteryRow } from "@/lib/types";

export default function GarageHome() {
  const { user } = useAuth();
  const { data: rows } = useApi<BatteryRow[]>("/batteries", 15000);
  return (
    <AppShell requireRole="garage">
      <h1 className="cond text-5xl font-extrabold leading-none">{user?.orgName || "Workshop"}</h1>
      <p className="mb-6 mt-2 text-muted">Scan a battery to read its BMS data and measure its modules.</p>
      <div className="grid gap-5 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <Panel className="p-5"><Scanner /></Panel>
        <Panel>
          <PanelHead title="Batteries in the workshop" hint="You see restricted data only for batteries located at your garage." />
          {rows ? <BatteryTable rows={rows} columns={["soce"]} empty="No battery in the workshop" /> : <Spinner />}
        </Panel>
      </div>
    </AppShell>
  );
}
