"use client";

import { FileDown } from "lucide-react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { BatteryTable } from "@/components/BatteryTable";
import { Badge, Button, Empty, ErrorNote, Panel, PanelHead, Spinner } from "@/components/ui";
import { download } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useAction, useApi } from "@/lib/hooks";
import type { BatteryRow, Decision, StatusRequest } from "@/lib/types";

export default function OwnerHome() {
  const { data: rows, reload } = useApi<BatteryRow[]>("/batteries", 15000);
  const { data: reqs } = useApi<StatusRequest[]>("/status-requests?state=AWAITING_CLIENT", 15000);
  const { data: decisions } = useApi<Decision[]>("/decisions", 30000);
  const { pending, error, run } = useAction();
  const ready = (rows || []).filter((r) => r.stage === "REMOVED");
  const all = rows || [];

  const generateAll = () => run("qr", async () => { await download("/passports/qr/batch", "qr_labels.pdf", "POST"); reload(); });

  return (
    <AppShell requireRole="owner">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="cond text-5xl font-extrabold leading-none">My batteries</h1>
          <p className="mt-2 text-muted">{all.length} passports, {all.filter((r) => r.status === "Waste").length} Waste, {all.filter((r) => r.qrIssuedAt).length} labels issued.</p>
        </div>
        <Button onClick={generateAll} busy={pending === "qr"} size="lg"><FileDown className="h-5 w-5" /> Generate all QR labels</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <Panel>
          <PanelHead title="Passports" />
          {rows ? <BatteryTable rows={all} columns={["location", "soce", "decision", "qr"]} /> : <Spinner />}
        </Panel>

        <aside className="space-y-5">
          <Panel>
            <PanelHead title="Waiting for the client" hint="Garage diagnoses the car owner has not answered yet" />
            {(reqs || []).length === 0 ? <Empty title="No question pending" /> : (
              <ul className="divide-y divide-line">
                {reqs!.map((r) => (
                  <li key={r.requestId}>
                    <Link href={`/p/${r.batteryPassportId}`} className="block px-5 py-3 hover:bg-paper/60">
                      <p className="cond text-lg font-bold">{r.batteryPassportId}</p>
                      <p className="line-clamp-2 text-sm">{r.diagnosis}</p>
                      <p className="mt-1 text-xs text-muted">{r.garageName}, {fmtDate(r.createdAt)}</p>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel>
            <PanelHead title="Ready to transfer" hint="Removed by the garage" />
            {ready.length === 0 ? <Empty title="Nothing to send" /> : (
              <ul className="divide-y divide-line">
                {ready.map((r) => (
                  <li key={r.batteryPassportId}><Link href={`/p/${r.batteryPassportId}`} className="flex items-center justify-between px-5 py-3 hover:bg-paper/60">
                    <span className="cond text-lg font-bold">{r.batteryPassportId}</span><span className="text-sm text-muted">{r.location}</span></Link></li>
                ))}
              </ul>
            )}
          </Panel>
          <Panel>
            <PanelHead title="Sorting centre decisions" />
            {(decisions || []).length === 0 ? <Empty title="No decision yet" /> : (
              <ul className="divide-y divide-line">
                {decisions!.slice(0, 6).map((d) => (
                  <li key={d.decisionId}><Link href={`/p/${d.batteryPassportId}`} className="block px-5 py-3 hover:bg-paper/60">
                    <div className="flex items-center justify-between"><span className="cond text-lg font-bold">{d.batteryPassportId}</span><Badge tone="ink">{d.option}</Badge></div>
                    <p className="line-clamp-2 text-sm text-muted">{d.justification}</p>
                  </Link></li>
                ))}
              </ul>
            )}
          </Panel>
        </aside>
      </div>
    </AppShell>
  );
}
