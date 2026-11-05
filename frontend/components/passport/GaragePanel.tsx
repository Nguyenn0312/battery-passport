"use client";

import clsx from "clsx";
import { ExternalLink, Wrench } from "lucide-react";
import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import type { PassportView } from "@/lib/types";
import { Badge, Button, ErrorNote, Input, Label, Panel, PanelHead, Textarea } from "../ui";
import { getField } from "./common";

function act(v: PassportView, key: string) {
  return v.actions.find((a) => a.action === key);
}

export function GaragePanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const bpid = encodeURIComponent(view.batteryPassportId);
  const mods = view.modules || [];
  const init = mods[0]?.initialResistance ?? null;
  const limit = mods[0]?.limit ?? null;
  const [ohms, setOhms] = useState<Record<number, string>>({});
  const [soce, setSoce] = useState("");
  const [accident, setAccident] = useState("");
  const { pending, error, run } = useAction();
  const wf = view.workflow;

  const preview = (i: number) => {
    const o = parseFloat(ohms[i]);
    if (!o || !limit) return null;
    return o / limit;
  };
  const faultyNow = mods.filter((m) => (preview(m.index) ?? m.ratio ?? 0) > 1).map((m) => m.index);
  const suggested = useMemo(() => {
    if (!faultyNow.length) return "";
    const parts = faultyNow.map((i) => {
      const r = preview(i) ?? mods.find((m) => m.index === i)?.ratio ?? 0;
      return `module ${i} at ${Math.round(r * 100)}% of the manufacturer limit`;
    });
    return `Garage measurement: ${parts.join(", ")}. The faulty module cannot be repaired on site; the pack is out of order.`;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [faultyNow.join(","), view]);
  const [diagnosis, setDiagnosis] = useState("");

  const measure = act(view, "record_measurement");
  const request = act(view, "request_waste");
  const removal = act(view, "confirm_removal");

  const saveMeasurements = () => run("measure", async () => {
    const items: Record<string, unknown>[] = [];
    for (const m of mods) {
      const o = parseFloat(ohms[m.index]);
      if (o > 0) items.push({ attribute: "resistanceIncrease", moduleIndex: m.index, measuredOhms: o });
    }
    if (soce) items.push({ attribute: "soce", value: parseFloat(soce) });
    if (accident.trim()) items.push({ attribute: "accidentInfo", value: accident.trim() });
    if (!items.length) throw new Error("Enter at least one value.");
    await api(`/batteries/${bpid}/measurements`, { method: "POST", json: { items } });
    setOhms({}); setSoce(""); setAccident("");
    onChange();
  });

  const sendRequest = () => run("request", async () => {
    await api(`/batteries/${bpid}/status-requests`, { method: "POST", json: { diagnosis: diagnosis || suggested, faultyModules: faultyNow } });
    onChange();
  });

  const remove = () => run("remove", async () => {
    await api(`/batteries/${bpid}/removal`, { method: "POST" });
    onChange();
  });

  const dismantling = getField(view, "dismantlingInfo")?.value as string | undefined;
  const safety = getField(view, "safetyMeasures")?.value as string | undefined;

  return (
    <div className="space-y-5">
      {view.accidentReports && view.accidentReports.length > 0 && (
        <Panel className="border-warn/40">
          <PanelHead title="Accident declared by the client" />
          <ul className="divide-y divide-line">
            {view.accidentReports.map((a) => (
              <li key={a.reportId} className="px-5 py-3 text-sm"><p className="font-semibold">{a.description}</p><p className="text-muted">{fmtDate(a.declaredAt)}</p></li>
            ))}
          </ul>
        </Panel>
      )}

      {view.status === "Original" && measure && (
        <Panel>
          <PanelHead title="Measure the modules" hint={`Initial resistance ${init ?? "?"} Ω per module, limit ${limit ?? "?"} Ω. BMS values are kept: every entry is added with your name.`} />
          <div className="grid grid-cols-2 gap-3 p-5 sm:grid-cols-5">
            {mods.map((m) => {
              const r = preview(m.index);
              return (
                <div key={m.index}>
                  <Label htmlFor={`m${m.index}`}>M{m.index} (Ω)</Label>
                  <Input id={`m${m.index}`} inputMode="decimal" placeholder={m.currentResistance?.toFixed(4) || ""} value={ohms[m.index] || ""}
                    onChange={(e) => setOhms({ ...ohms, [m.index]: e.target.value.replace(",", ".") })} />
                  <p className={clsx("mt-1 text-xs font-semibold", r === null ? "text-muted" : r > 1 ? "text-bad" : "text-good")}>
                    {r === null ? `BMS ${m.ratio !== null ? Math.round(m.ratio * 100) + "%" : "n/a"}` : `${Math.round(r * 100)}% of limit`}
                  </p>
                </div>
              );
            })}
          </div>
          <div className="grid gap-3 border-t border-line p-5 sm:grid-cols-2">
            <div>
              <Label htmlFor="soce">SOCE measured (%)</Label>
              <Input id="soce" inputMode="decimal" value={soce} onChange={(e) => setSoce(e.target.value.replace(",", "."))} placeholder="optional" />
            </div>
            <div>
              <Label htmlFor="acc">Accident information (#93)</Label>
              <Input id="acc" value={accident} onChange={(e) => setAccident(e.target.value)} placeholder="optional, e.g. report link" />
            </div>
          </div>
          <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3">
            <span className="text-sm text-muted">{wf?.garageMeasurements ? `${wf.garageMeasurements} garage measurements recorded` : "No garage measurement yet"}</span>
            <Button onClick={saveMeasurements} busy={pending === "measure"} disabled={!measure.allowed}>Save measurements</Button>
          </div>
        </Panel>
      )}

      {view.status === "Original" && request && (
        <Panel>
          <PanelHead title="Ask to put the battery to waste" hint="The client answers first with your diagnosis and the warranty coverage; if they agree, the passport owner approves Original to Waste." />
          {wf?.openRequest ? (
            <div className="space-y-2 p-5 text-sm">
              {wf.openRequest.state === "AWAITING_CLIENT" ? <Badge tone="warn">Waiting for the client&apos;s answer</Badge>
                : <Badge tone="warn">Client agreed{wf.openRequest.consentAt ? ` on ${fmtDate(wf.openRequest.consentAt)}` : ""}, waiting for the owner</Badge>}
              <p>{wf.openRequest.diagnosis}</p>
              {wf.openRequest.consentComment && <p className="text-muted">Client comment: {wf.openRequest.consentComment}</p>}
              <p className="text-muted">Sent {fmtDate(wf.openRequest.createdAt)}</p>
            </div>
          ) : (
            <div className="space-y-3 p-5">
              {wf?.lastRequest?.state === "REJECTED" && (
                <p className="rounded-lg bg-warn-tint px-3 py-2 text-sm text-warn">Last request rejected by the owner: {wf.lastRequest.decisionReason}</p>
              )}
              {wf?.lastRequest?.state === "DECLINED_BY_CLIENT" && (
                <p className="rounded-lg bg-warn-tint px-3 py-2 text-sm text-warn">
                  The client kept the battery on {fmtDate(wf.lastRequest.consentAt)}{wf.lastRequest.consentComment ? `: ${wf.lastRequest.consentComment}` : "."} You can ask again at the next visit.
                </p>
              )}
              <div>
                <Label htmlFor="diag">Diagnosis</Label>
                <Textarea id="diag" value={diagnosis || suggested} onChange={(e) => setDiagnosis(e.target.value)} placeholder="Describe the fault and the faulty module" />
              </div>
              {!request.allowed && <p className="text-sm text-muted first-letter:uppercase">{request.reason}</p>}
              <Button onClick={sendRequest} busy={pending === "request"} disabled={!request.allowed || (diagnosis || suggested).length < 5}>
                Ask the client and the owner
              </Button>
            </div>
          )}
        </Panel>
      )}

      {view.status === "Waste" && removal && (
        <Panel className={removal.allowed ? "border-cell" : undefined}>
          <PanelHead title={removal.allowed ? "Remove the battery safely" : "Battery removed"}
            hint={removal.allowed ? "The owner approved the Waste status. Follow the manufacturer's dismantling and safety information." : "The passport owner will now send it to a sorting centre."} />
          <div className="space-y-2 p-5 text-sm">
            {dismantling && <a className="flex items-center gap-2 font-semibold text-cell hover:underline" href={dismantling} target="_blank" rel="noreferrer"><Wrench className="h-4 w-4" /> Dismantling manual (#36) <ExternalLink className="h-3.5 w-3.5" /></a>}
            {safety && <a className="flex items-center gap-2 font-semibold text-cell hover:underline" href={safety} target="_blank" rel="noreferrer"><Wrench className="h-4 w-4" /> Safety measures (#39) <ExternalLink className="h-3.5 w-3.5" /></a>}
            {removal.allowed && <Button className="mt-2" onClick={remove} busy={pending === "remove"}>Confirm safe removal</Button>}
          </div>
        </Panel>
      )}
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}
