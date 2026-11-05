"use client";

import { QrCode } from "lucide-react";
import { useState } from "react";
import { api, download } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import type { PassportView } from "@/lib/types";
import { Badge, Button, Dialog, ErrorNote, Input, Label, Panel, PanelHead, Select, Textarea } from "../ui";


export function OwnerPanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const bpid = view.batteryPassportId;
  const enc = encodeURIComponent(bpid);
  const wf = view.workflow;
  const req = wf?.openRequest;
  const { pending, error, run } = useAction();
  const [rejectOpen, setRejectOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [editOpen, setEditOpen] = useState(false);
  const editable = view.editableStatic || [];
  const [editKey, setEditKey] = useState(editable[0]?.key || "");
  const [editValue, setEditValue] = useState("");
  const transferAct = view.actions.find((a) => a.action === "send_transfer");
  const { data: centres } = useApi<{ orgId: string; name: string; city: string }[]>(
    view.status === "Waste" ? "/organizations?type=SORTING_CENTRE" : null);
  const [centre, setCentre] = useState("");

  const approve = () => run("approve", async () => { await api(`/status-requests/${req!.requestId}/approve`, { method: "POST" }); onChange(); });
  const reject = () => run("reject", async () => {
    await api(`/status-requests/${req!.requestId}/reject`, { method: "POST", json: { reason } });
    setRejectOpen(false); setReason(""); onChange();
  });
  const transfer = () => run("transfer", async () => {
    await api(`/batteries/${enc}/transfers`, { method: "POST", json: { toOrgId: centre || centres?.[0]?.orgId } });
    onChange();
  });
  const qr = () => run("qr", async () => { await download(`/passports/${enc}/qr`, `${bpid}-qr.png`); onChange(); });
  const saveEdit = () => run("edit", async () => {
    await api(`/batteries/${enc}/static`, { method: "PATCH", json: { [editKey]: editValue } });
    setEditOpen(false); setEditValue(""); onChange();
  });

  return (
    <div className="space-y-5">
      {req && req.state === "AWAITING_CLIENT" && (
        <Panel>
          <PanelHead title={`${req.garageName || "The garage"} reported a fault`} hint={`Waiting for the client's consent (NEW-05) before you can decide. Reported ${fmtDate(req.createdAt)}.`} />
          <p className="p-5 text-sm">{req.diagnosis}</p>
        </Panel>
      )}
      {req && req.state === "OPEN" && (
        <Panel className="border-warn">
          <PanelHead title={`${req.garageName || "The garage"} requests Original to Waste`} hint={`Reported by ${req.requestedByName}, ${fmtDate(req.createdAt)}`} />
          <div className="space-y-3 p-5 text-sm">
            <p className="text-[15px]">{req.diagnosis}</p>
            <div className="flex flex-wrap gap-2">
              {(req.faultyModules || []).map((m) => <Badge key={m} tone="bad">Module {m} faulty</Badge>)}
              {req.clientConsent === "YES" && <Badge tone="good">Client agreed {fmtDate(req.consentAt, false)}</Badge>}
              <Badge tone={req.warrantyCovered ? "good" : "muted"}>{req.warrantyCovered ? `Under warranty until ${req.warrantyUntil}` : "Warranty expired"}</Badge>
            </div>
            <p className="text-muted">Compare the garage measurements with the BMS values in the pack view and the history tab before approving.</p>
            <div className="flex flex-wrap gap-2 pt-1">
              <Button onClick={approve} busy={pending === "approve"}>Approve Waste</Button>
              <Button variant="secondary" onClick={() => setRejectOpen(true)}>Reject</Button>
            </div>
          </div>
        </Panel>
      )}

      {view.status === "Waste" && transferAct && (
        <Panel className={transferAct.allowed ? "border-cell" : undefined}>
          <PanelHead title="Send to a sorting centre"
            hint={transferAct.allowed ? "The garage confirmed the removal. The centre is notified and checks the status at reception." : transferAct.reason ? transferAct.reason.charAt(0).toUpperCase() + transferAct.reason.slice(1) + "." : undefined} />
          {transferAct.allowed && (
            <div className="flex flex-col gap-2 p-5 sm:flex-row">
              <label htmlFor="centre" className="sr-only">Sorting centre</label>
              <Select id="centre" value={centre} onChange={(e) => setCentre(e.target.value)}>
                {(centres || []).map((c) => <option key={c.orgId} value={c.orgId}>{c.name}, {c.city}</option>)}
              </Select>
              <Button onClick={transfer} busy={pending === "transfer"} className="shrink-0">Send battery</Button>
            </div>
          )}
        </Panel>
      )}

      {wf?.transfer && (
        <Panel>
          <PanelHead title="Transfer" />
          <div className="space-y-1 p-5 text-sm">
            <p><span className="text-muted">From</span> {wf.transfer.fromOrgName || "garage"} <span className="text-muted">to</span> {wf.transfer.toOrgName}</p>
            <p><Badge tone={wf.transfer.state === "RECEIVED" ? "good" : "warn"}>{wf.transfer.state === "RECEIVED" ? `Received ${fmtDate(wf.transfer.receivedAt)}` : "In transfer"}</Badge></p>
          </div>
        </Panel>
      )}

      {wf?.decision && (
        <Panel className="border-ink">
          <PanelHead title={`Sorting centre decision: ${wf.decision.option}`} hint={`${wf.decision.centre}, ${wf.decision.authorName}, ${fmtDate(wf.decision.decidedAt)}`} />
          <div className="space-y-2 p-5 text-sm">
            <p>{wf.decision.justification}</p>
            <div className="flex flex-wrap gap-2">
              {wf.decision.score !== null && <Badge tone="cell">S = {wf.decision.score}</Badge>}
              {wf.decision.demandId && <Badge tone="muted">{wf.decision.demandId}</Badge>}
              <Badge tone={wf.decision.accepted ? "good" : "warn"}>{wf.decision.accepted ? "Recommendation accepted" : `Override of ${wf.decision.recommended}`}</Badge>
            </div>
          </div>
        </Panel>
      )}

      <Panel>
        <PanelHead title="QR label" hint={view.qr?.issuedAt ? `Issued ${fmtDate(view.qr.issuedAt)}. The label only holds the link, so reissuing never changes it.` : "No label issued yet."} />
        <div className="flex flex-wrap items-center gap-2 p-5">
          <Button variant="secondary" onClick={qr} busy={pending === "qr"}><QrCode className="h-4 w-4" />{view.qr?.issuedAt ? "Reissue PNG" : "Generate QR"}</Button>
          <Button variant="ghost" onClick={() => setEditOpen(true)}>Edit static data</Button>
          {view.qr?.url && <span className="break-all text-xs text-muted">{view.qr.url}</span>}
        </div>
      </Panel>
      <ErrorNote>{error}</ErrorNote>

      <Dialog open={rejectOpen} onOpenChange={setRejectOpen} title="Reject the request" description="The status stays Original and the garage receives your reason.">
        <Label htmlFor="reason">Reason</Label>
        <Textarea id="reason" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Measure module 3 again after a full charge" />
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setRejectOpen(false)}>Cancel</Button>
          <Button variant="danger" onClick={reject} busy={pending === "reject"} disabled={reason.trim().length < 3}>Reject request</Button>
        </div>
      </Dialog>

      <Dialog open={editOpen} onOpenChange={setEditOpen} title="Edit static data" description="Stored as a new revision with your name; the original value stays in the passport history.">
        <div className="space-y-3">
          <div>
            <Label htmlFor="ek">Attribute</Label>
            <Select id="ek" value={editKey} onChange={(e) => setEditKey(e.target.value)}>
              {editable.map((f) => <option key={f.key} value={f.key}>{f.label} ({f.attr})</option>)}
            </Select>
            <p className="mt-1 text-xs text-muted">Current: {String(editable.find((f) => f.key === editKey)?.value ?? "not provided")}. The list comes from the access matrix (owner, Editing = Yes); the passport identifier #1 stays locked.</p>
          </div>
          <div>
            <Label htmlFor="ev">New value</Label>
            <Input id="ev" value={editValue} onChange={(e) => setEditValue(e.target.value)} />
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setEditOpen(false)}>Cancel</Button>
            <Button onClick={saveEdit} busy={pending === "edit"} disabled={!editValue.trim()}>Save revision</Button>
          </div>
        </div>
      </Dialog>
    </div>
  );
}
