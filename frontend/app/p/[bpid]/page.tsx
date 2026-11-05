"use client";

import clsx from "clsx";
import { Eye, Lock } from "lucide-react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { PackGraphic, SoceMeter } from "@/components/PackGraphic";
import { StageStepper } from "@/components/StageStepper";
import { ClientHealth, ClientPanel } from "@/components/passport/ClientPanel";
import { DataSections, EventLog, MeasurementTable, num } from "@/components/passport/common";
import { GaragePanel } from "@/components/passport/GaragePanel";
import { OwnerPanel } from "@/components/passport/OwnerPanel";
import { InspectionPanel, ReceptionPanel, RecommendationPanel } from "@/components/passport/SortingPanel";
import { Badge, Empty, Panel, PanelHead, Spinner, Tabs } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { PassportView } from "@/lib/types";

function Header({ v }: { v: PassportView }) {
  const role = v.viewer.role;
  return (
    <header className="rounded-xl border border-line bg-white">
      <div className="flex flex-wrap items-start justify-between gap-4 p-5 md:p-6">
        <div className="min-w-0">
          <p className="text-sm text-muted">{v.category}</p>
          <h1 className="cond text-5xl font-extrabold leading-none tracking-tight sm:text-6xl">{v.batteryPassportId}</h1>
          <p className="mt-2 text-[15px]"><span className="font-semibold">{v.model.name}</span> <span className="text-muted">by {v.manufacturer}, serial {v.batteryId}</span></p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {v.status ? (
            <span className={clsx("cond rounded-lg px-4 py-1.5 text-2xl font-bold", v.status === "Waste" ? "bg-bad text-white" : "bg-good text-white")}>{v.status}</span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-lg bg-paper px-3 py-1.5 text-sm text-muted"><Lock className="h-4 w-4" /> Status reserved to legitimate interest</span>
          )}
          <Badge tone={role === "public" ? "muted" : "cell"}><Eye className="h-3.5 w-3.5" /> {v.viewer.label} view</Badge>
        </div>
      </div>
      {v.stage && (
        <div className="border-t border-line px-5 py-4 md:px-6">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 text-sm">
            <span><span className="font-semibold">{v.stage.label}</span>{v.location?.name && <span className="text-muted">, at {v.location.name}</span>}</span>
          </div>
          <StageStepper stage={v.stage.code} />
        </div>
      )}
      {v.viewer.note && <p className="border-t border-line bg-warn-tint px-5 py-2.5 text-sm text-warn md:px-6">{v.viewer.note}</p>}
      {!v.viewer.loggedIn && (
        <p className="border-t border-line px-5 py-2.5 text-sm text-muted md:px-6">
          Public data only (Annex XIII). <Link href={`/login?next=/p/${encodeURIComponent(v.batteryPassportId)}`} className="font-semibold text-cell hover:underline">Log in</Link> to see your role&apos;s view.
        </p>
      )}
    </header>
  );
}

function RolePanel({ v, reload }: { v: PassportView; reload: () => void }) {
  const role = v.viewer.role;
  if (role === "garage") return <GaragePanel view={v} onChange={reload} />;
  if (role === "owner") return <OwnerPanel view={v} onChange={reload} />;
  if (role === "client") return <ClientPanel view={v} onChange={reload} />;
  if (role === "sorting") {
    const incoming = v.workflow?.transfer?.state === "IN_TRANSFER" && v.stage?.code === "IN_TRANSFER";
    if (incoming) return <ReceptionPanel view={v} onChange={reload} />;
    return <InspectionPanel view={v} onChange={reload} />;
  }
  return null;
}

function Overview({ v, reload }: { v: PassportView; reload: () => void }) {
  const role = v.viewer.role;
  const soce = num(v, "soce");
  const atCentre = role === "sorting" && ["AT_CENTRE", "DECIDED"].includes(v.stage?.code || "");
  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)]">
        <div className="order-2 space-y-5 lg:order-1">
          {role === "client" ? <ClientHealth view={v} /> : v.modules && !atCentre && (
            <Panel>
              <PanelHead title="Modules" hint="Internal resistance of each module against the manufacturer limit, latest value from any source." />
              <div className="p-5"><PackGraphic modules={v.modules} /></div>
            </Panel>
          )}
          {role !== "client" && soce !== null && (
            <Panel>
              <PanelHead title="State of certified energy" hint="Marks show the market demand thresholds." />
              <div className="flex items-center gap-5 p-5">
                <span className="cond text-5xl font-extrabold tabular-nums">{soce}%</span>
                <div className="flex-1"><SoceMeter value={soce} /></div>
              </div>
            </Panel>
          )}
          {role === "public" && (
            <Panel>
              <PanelHead title="What this page shows" />
              <p className="p-5 text-sm text-muted">Identification, manufacturer, model and the public static data of the passport. Health, status and module data are reserved to the garage, the manufacturer, the sorting centre and the owner of the car.</p>
            </Panel>
          )}
        </div>
        <div className="order-1 lg:order-2"><RolePanel v={v} reload={reload} /></div>
      </div>
      {atCentre && <RecommendationPanel view={v} onChange={reload} />}
    </div>
  );
}

export default function PassportPage({ params }: { params: { bpid: string } }) {
  const bpid = decodeURIComponent(params.bpid);
  const { data: v, error, loading, reload } = useApi<PassportView>(`/p/${encodeURIComponent(bpid)}`);

  return (
    <AppShell>
      {loading && !v && <Spinner label="Opening the passport" />}
      {error && !v && (
        <Panel className="mx-auto max-w-lg">
          <Empty title={error.status === 404 ? "Passport not found" : "The passport could not be opened"}>
            {error.status === 404 ? `No battery passport has the identifier ${bpid}. Check the label or scan it again.` : error.message}
          </Empty>
        </Panel>
      )}
      {v && (
        <div className="space-y-5">
          <Header v={v} />
          <Tabs tabs={[
            { value: "overview", label: "Overview", content: <Overview v={v} reload={reload} /> },
            { value: "data", label: "Passport data", content: <DataSections view={v} /> },
            ...(v.measurements ? [{ value: "measures", label: "Measurements", count: v.measurements.length,
              content: <Panel><PanelHead title="Measurement log" hint="Health values are only ever added, with their source and author. Nothing overwrites an earlier value." /><MeasurementTable items={v.measurements} /></Panel> }] : []),
            ...(v.events ? [{ value: "events", label: "Event log", count: v.events.length,
              content: <EventLog bpid={v.batteryPassportId} events={v.events} canVerify={["owner", "sorting"].includes(v.viewer.role)} /> }] : []),
          ]} />
        </div>
      )}
    </AppShell>
  );
}
