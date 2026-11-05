"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Badge, Button, Dialog, ErrorNote, Input, Label, Panel, PanelHead, Select, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import type { DemandView } from "@/lib/types";

const URG = { High: "bad", Medium: "warn", Low: "muted" } as const;
const EMPTY = { option: "Repurpose", useCase: "", company: "", location: "", categoriesAccepted: ["EV"], chemistry: "Any", minSoce: 70, capacityKwh: 100, deadline: "" };

export default function DemandPage() {
  const { data, reload } = useApi<DemandView[]>("/market-demand");
  const [open, setOpen] = useState(false);
  const [f, setF] = useState<typeof EMPTY>(EMPTY);
  const { pending, error, run } = useAction();

  const toggle = (d: DemandView) => run(d.demandId, async () => { await api(`/market-demand/${d.demandId}`, { method: "PATCH", json: { open: !d.open } }); reload(); });
  const add = () => run("add", async () => { await api("/market-demand", { method: "POST", json: f }); setOpen(false); setF(EMPTY); reload(); });
  const cat = (c: string) => setF({ ...f, categoriesAccepted: f.categoriesAccepted.includes(c) ? f.categoriesAccepted.filter((x) => x !== c) : [...f.categoriesAccepted, c] });

  return (
    <AppShell requireRole="sorting">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="cond text-5xl font-extrabold leading-none">Market demand</h1>
          <p className="mt-2 text-muted">Who needs a second-life battery right now. Urgency comes from the deadline: high within 90 days, medium within 180.</p>
        </div>
        <Button size="lg" onClick={() => setOpen(true)}><Plus className="h-5 w-5" /> Add a demand</Button>
      </div>
      <ErrorNote>{error}</ErrorNote>
      <Panel>
        <PanelHead title="Catalogue" hint="Closing an entry removes it from the matching without deleting it." />
        {!data ? <Spinner /> : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead><tr className="border-b border-line text-left text-muted">
                <th className="px-5 py-2.5 font-semibold">Demand</th><th className="px-3 py-2.5 font-semibold">Option</th>
                <th className="px-3 py-2.5 font-semibold">Accepts</th><th className="px-3 py-2.5 text-right font-semibold">Min SOCE</th>
                <th className="px-3 py-2.5 text-right font-semibold">Capacity</th><th className="px-3 py-2.5 font-semibold">Deadline</th><th className="px-5 py-2.5" />
              </tr></thead>
              <tbody className="divide-y divide-line">
                {data.map((d) => (
                  <tr key={d.demandId} className={d.open ? "" : "opacity-50"}>
                    <td className="px-5 py-3"><p className="font-semibold">{d.demandId}, {d.useCase}</p><p className="text-muted">{d.company}, {d.location}</p></td>
                    <td className="px-3 py-3"><Badge tone="ink">{d.option}</Badge></td>
                    <td className="px-3 py-3">{(d.categoriesAccepted || []).join(", ")}{d.chemistry && d.chemistry !== "Any" ? `, ${d.chemistry} only` : ""}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{d.minSoce}%</td>
                    <td className="px-3 py-3 text-right tabular-nums">{d.capacityKwh.toLocaleString("en-GB")} kWh</td>
                    <td className="px-3 py-3"><span className="tabular-nums">{d.deadline}</span> <Badge tone={URG[d.urgency as keyof typeof URG] || "muted"}>{d.urgency}</Badge></td>
                    <td className="px-5 py-3 text-right"><Button size="sm" variant="secondary" busy={pending === d.demandId} onClick={() => toggle(d)}>{d.open ? "Close" : "Reopen"}</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Dialog open={open} onOpenChange={setOpen} title="Add a market demand">
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div><Label htmlFor="opt">Option</Label>
              <Select id="opt" value={f.option} onChange={(e) => setF({ ...f, option: e.target.value })}>
                <option>Reuse</option><option>Remanufacture</option><option>Repurpose</option>
              </Select></div>
            <div><Label htmlFor="chem">Chemistry</Label><Input id="chem" value={f.chemistry} onChange={(e) => setF({ ...f, chemistry: e.target.value })} /></div>
          </div>
          <div><Label htmlFor="uc">Use case</Label><Input id="uc" value={f.useCase} onChange={(e) => setF({ ...f, useCase: e.target.value })} placeholder="e.g. Buffer storage for a car park" /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><Label htmlFor="co">Company</Label><Input id="co" value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></div>
            <div><Label htmlFor="lo">Location</Label><Input id="lo" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} /></div>
          </div>
          <fieldset><legend className="mb-1 text-sm font-semibold">Categories accepted</legend>
            <div className="flex gap-2">{["EV", "LMT"].map((c) => (
              <button key={c} type="button" aria-pressed={f.categoriesAccepted.includes(c)} onClick={() => cat(c)}
                className={f.categoriesAccepted.includes(c) ? "rounded-full bg-ink px-3 py-1 text-sm text-white" : "rounded-full border border-line px-3 py-1 text-sm"}>{c}</button>))}</div>
          </fieldset>
          <div className="grid grid-cols-3 gap-3">
            <div><Label htmlFor="ms">Min SOCE %</Label><Input id="ms" type="number" value={f.minSoce} onChange={(e) => setF({ ...f, minSoce: Number(e.target.value) })} /></div>
            <div><Label htmlFor="cap">kWh</Label><Input id="cap" type="number" value={f.capacityKwh} onChange={(e) => setF({ ...f, capacityKwh: Number(e.target.value) })} /></div>
            <div><Label htmlFor="dl">Deadline</Label><Input id="dl" type="date" value={f.deadline} onChange={(e) => setF({ ...f, deadline: e.target.value })} /></div>
          </div>
          <ErrorNote>{error}</ErrorNote>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button onClick={add} busy={pending === "add"} disabled={!f.useCase || !f.company || !f.deadline || !f.categoriesAccepted.length}>Add demand</Button>
          </div>
        </div>
      </Dialog>
    </AppShell>
  );
}
