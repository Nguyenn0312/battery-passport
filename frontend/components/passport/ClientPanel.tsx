"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import type { PassportView } from "@/lib/types";
import { SoceMeter } from "../PackGraphic";
import { Badge, Button, ErrorNote, Input, Label, Panel, PanelHead, Textarea } from "../ui";
import { num } from "./common";

const PLAIN: Record<string, string> = {
  IN_SERVICE: "Your battery is in service.",
  AWAITING_CLIENT: "The garage found a fault and needs your answer.",
  AWAITING_OWNER: "The garage reported a fault. The manufacturer is checking the diagnosis.",
  WASTE: "The manufacturer confirmed the battery is out of order. The garage will remove it.",
  REMOVED: "The battery has been removed from your car.",
  IN_TRANSFER: "The battery is on its way to a sorting centre.",
  AT_CENTRE: "The battery reached a sorting centre.",
  DECIDED: "The sorting centre decided what happens to the battery next.",
};

export function ClientHealth({ view }: { view: PassportView }) {
  const soce = num(view, "soce");
  const cycles = num(view, "cycles");
  return (
    <Panel>
      <PanelHead title="Health" hint="State of certified energy: how much of the original usable energy is left." />
      <div className="space-y-4 p-5">
        <div className="flex items-end justify-between">
          <span className="cond text-6xl font-extrabold leading-none tabular-nums">{soce ?? "?"}<span className="text-3xl">%</span></span>
          {view.warranty && (
            <Badge tone={view.warranty.covered ? "good" : "muted"}>{view.warranty.covered ? `Warranty until ${fmtDate(view.warranty.until, false)}` : "Warranty expired"}</Badge>
          )}
        </div>
        <SoceMeter value={soce} marks={[50, 70, 85]} />
        {cycles !== null && <p className="text-sm text-muted">{cycles.toLocaleString("en-GB")} full charge cycles so far.</p>}
      </div>
    </Panel>
  );
}

export function ClientPanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const { pending, error, run } = useAction();
  const [desc, setDesc] = useState("");
  const [date, setDate] = useState("");
  const [sent, setSent] = useState(false);
  const accident = view.actions.find((a) => a.action === "declare_accident");
  const consentAct = view.actions.find((a) => a.action === "client_consent");
  const last = view.workflow?.lastRequest;
  const [comment, setComment] = useState("");
  const answer = (accept: boolean) => run(accept ? "yes" : "no", async () => {
    await api(`/status-requests/${last!.requestId}/consent`, { method: "POST", json: { accept, comment } });
    setComment(""); onChange();
  });

  const declare = () => run("acc", async () => {
    await api(`/batteries/${encodeURIComponent(view.batteryPassportId)}/accident-reports`, {
      method: "POST", json: { description: desc, occurredAt: date || undefined } });
    setDesc(""); setDate(""); setSent(true); onChange();
  });

  return (
    <div className="space-y-5">
      {consentAct?.allowed && last && (
        <Panel className="border-2 border-warn">
          <PanelHead title={`${last.garageName || "Your garage"} asks to put the battery to waste`}
            hint="You decide first. If you say no, you keep the battery and come back at the next problem." />
          <div className="space-y-3 p-5">
            <p className="text-[15px]">{last.diagnosis}</p>
            <div className="flex flex-wrap gap-2">
              {(last.faultyModules || []).map((m) => <Badge key={m} tone="bad">Module {m} faulty</Badge>)}
              <Badge tone={last.warrantyCovered ? "good" : "muted"}>{last.warrantyCovered ? `Under warranty until ${fmtDate(last.warrantyUntil, false)}` : "Warranty expired"}</Badge>
            </div>
            <div>
              <Label htmlFor="cmt">Comment for the garage (optional)</Label>
              <Input id="cmt" value={comment} onChange={(e) => setComment(e.target.value)} />
            </div>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Button size="lg" onClick={() => answer(true)} busy={pending === "yes"}>Yes, it can go to waste</Button>
              <Button size="lg" variant="secondary" onClick={() => answer(false)} busy={pending === "no"}>No, I keep my battery</Button>
            </div>
          </div>
        </Panel>
      )}
      <Panel>
        <PanelHead title="Status" />
        <div className="space-y-2 p-5 text-[15px]">
          <p className="font-semibold">{PLAIN[view.stage?.code || "IN_SERVICE"]}</p>
          {last && last.diagnosis && <p className="text-sm text-muted">Garage diagnosis: {last.diagnosis}</p>}
          {last?.clientConsent && (
            <p className="text-sm text-muted">Your answer on {fmtDate(last.consentAt)}: <strong className="text-ink">{last.clientConsent === "YES" ? "yes, it can go to waste" : "no, I keep it"}</strong>.</p>
          )}
          <p className="text-sm text-muted">You decide whether the battery may go to waste when the garage asks. After that, the status change belongs to the manufacturer and the end-of-life decision to the sorting centre.</p>
        </div>
      </Panel>
      {accident && view.status === "Original" && (
        <Panel>
          <PanelHead title="Declare an accident" hint="Sent to the garage holding your battery. Only the description is stored, no personal data." />
          <div className="space-y-3 p-5">
            <div>
              <Label htmlFor="desc">What happened</Label>
              <Textarea id="desc" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="e.g. Rear collision at low speed, underbody hit" />
            </div>
            <div>
              <Label htmlFor="when">When</Label>
              <Input id="when" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
            </div>
            {sent && <p className="text-sm font-semibold text-good">Declaration sent to the garage.</p>}
            <Button onClick={declare} busy={pending === "acc"} disabled={desc.trim().length < 3}>Send declaration</Button>
          </div>
        </Panel>
      )}
      <ErrorNote>{error}</ErrorNote>
    </div>
  );
}
