"use client";

import clsx from "clsx";
import { Check, ShieldCheck, X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import type { PassportView, Recommendation } from "@/lib/types";
import { PackGraphic } from "../PackGraphic";
import { Badge, Button, ErrorNote, Input, Label, Panel, PanelHead, Select, Spinner, Textarea } from "../ui";

const DEFECTS = ["Swelling", "Deformed casing", "Corrosion", "Overheating marks", "Scratches", "Leak", "Discoloration"];
const SEVERITY: { v: "None" | "Minor" | "Severe"; label: string; tone: string }[] = [
  { v: "None", label: "No defect", tone: "data-[on=true]:bg-good data-[on=true]:text-white" },
  { v: "Minor", label: "Minor", tone: "data-[on=true]:bg-warn data-[on=true]:text-white" },
  { v: "Severe", label: "Severe", tone: "data-[on=true]:bg-bad data-[on=true]:text-white" },
];
const OPTION_ORDER = ["Reuse", "Remanufacture", "Repurpose", "Recycle"];

export function ReceptionPanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const tr = view.workflow?.transfer;
  const { pending, error, run } = useAction();
  const receive = () => run("rx", async () => { await api(`/transfers/${tr!.transferId}/receive`, { method: "POST" }); onChange(); });
  const waste = view.status === "Waste";
  return (
    <Panel className="border-cell">
      <PanelHead title="Confirm reception" hint={`Sent from ${tr?.fromOrgName || "the garage"} on ${fmtDate(tr?.createdAt)}.`} />
      <div className="space-y-3 p-5">
        <ul className="space-y-1.5 text-sm">
          <li className="flex items-center gap-2">{waste ? <Check className="h-4 w-4 text-good" /> : <X className="h-4 w-4 text-bad" />} Passport status is <strong>{view.status}</strong></li>
          {view.workflow?.clientConsent && (
            <li className="flex items-center gap-2">
              {!view.workflow.clientConsent.clientLinked || view.workflow.clientConsent.clientConsent === "YES"
                ? <Check className="h-4 w-4 text-good" /> : <X className="h-4 w-4 text-bad" />}
              {!view.workflow.clientConsent.clientLinked ? "No car owner linked to this battery"
                : view.workflow.clientConsent.clientConsent === "YES" ? `Waste validated by the car owner on ${fmtDate(view.workflow.clientConsent.consentAt, false)}`
                : "Waste not validated by the car owner"}
            </li>
          )}
          <li className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-cell" /> The hash chain is recomputed when you confirm</li>
        </ul>
        <ErrorNote>{error}</ErrorNote>
        <Button size="lg" onClick={receive} busy={pending === "rx"} disabled={!waste}>Confirm reception</Button>
      </div>
    </Panel>
  );
}

export function InspectionPanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const mods = view.modules || [];
  const firstTodo = mods.find((m) => !m.latestInspection)?.index ?? 1;
  const [sel, setSel] = useState(firstTodo);
  const [severity, setSeverity] = useState<"None" | "Minor" | "Severe">("None");
  const [defects, setDefects] = useState<string[]>([]);
  const [desc, setDesc] = useState("");
  const [ohms, setOhms] = useState("");
  const { pending, error, run } = useAction();
  const allowed = view.actions.find((a) => a.action === "inspect")?.allowed;
  const m = mods.find((x) => x.index === sel);
  const inspected = view.workflow?.inspectedModules || [];

  const save = () => run("insp", async () => {
    await api(`/modules/${encodeURIComponent(m!.moduleId)}/inspections`, {
      method: "POST", json: { severity, defects, description: desc, measuredOhms: ohms ? parseFloat(ohms) : undefined } });
    setSeverity("None"); setDefects([]); setDesc(""); setOhms("");
    const next = mods.find((x) => x.index !== sel && !inspected.includes(x.index));
    if (next) setSel(next.index);
    onChange();
  });

  return (
    <Panel>
      <PanelHead title="Inspect the modules" hint={`${inspected.length} of 5 inspected. Tap a module to inspect it, visually and technically.`} />
      <div className="p-5">
        <PackGraphic modules={mods} selected={sel} onSelect={setSel} compact />
      </div>
      {m && (
        <div className="space-y-4 border-t border-line p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h3 className="cond text-2xl font-bold">Module {m.index}</h3>
            <span className="text-sm text-muted">
              {m.currentResistance ? `${m.currentResistance.toFixed(4)} Ω, ${Math.round((m.ratio || 0) * 100)}% of limit` : "no resistance value"}
              {m.latestInspection && `, last inspection ${m.latestInspection.severity}`}
            </span>
          </div>
          {allowed ? (
            <>
              <div role="radiogroup" aria-label="Severity" className="grid grid-cols-3 gap-1 rounded-lg bg-paper p-1">
                {SEVERITY.map((s) => (
                  <button key={s.v} role="radio" aria-checked={severity === s.v} data-on={severity === s.v} onClick={() => setSeverity(s.v)}
                    className={clsx("rounded-md py-2 text-sm font-semibold text-muted", s.tone)}>{s.label}</button>
                ))}
              </div>
              {severity !== "None" && (
                <div className="flex flex-wrap gap-1.5">
                  {DEFECTS.map((d) => {
                    const on = defects.includes(d);
                    return <button key={d} type="button" aria-pressed={on} onClick={() => setDefects(on ? defects.filter((x) => x !== d) : [...defects, d])}
                      className={clsx("rounded-full border px-3 py-1 text-sm", on ? "border-ink bg-ink text-white" : "border-line bg-white")}>{d}</button>;
                  })}
                </div>
              )}
              <div className="grid gap-3 sm:grid-cols-[1fr_10rem]">
                <div>
                  <Label htmlFor="idesc">Notes</Label>
                  <Input id="idesc" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder={severity === "None" ? "No visible defect" : "What you saw"} />
                </div>
                <div>
                  <Label htmlFor="iohm">Resistance (Ω)</Label>
                  <Input id="iohm" inputMode="decimal" value={ohms} onChange={(e) => setOhms(e.target.value.replace(",", "."))} placeholder="optional" />
                </div>
              </div>
              <ErrorNote>{error}</ErrorNote>
              <Button onClick={save} busy={pending === "insp"}>Save inspection of M{m.index}</Button>
            </>
          ) : (
            <p className="text-sm text-muted">{m.latestInspection?.description || "No inspection."}</p>
          )}
        </div>
      )}
    </Panel>
  );
}

export function RecommendationPanel({ view, onChange }: { view: PassportView; onChange: () => void }) {
  const bpid = encodeURIComponent(view.batteryPassportId);
  const [profile, setProfile] = useState("current");
  const inspectedKey = (view.workflow?.inspectedModules || []).join(",");
  const { data: rec, error: loadErr, reload, loading } = useApi<Recommendation>(`/batteries/${bpid}/recommendation?profile=${profile}`);
  useEffect(() => { reload(); }, [inspectedKey, reload]);
  const decided = view.workflow?.decision;
  const decide = view.actions.find((a) => a.action === "decide");
  const [option, setOption] = useState<string>("");
  const [demand, setDemand] = useState<string>("");
  const [why, setWhy] = useState("");
  const { pending, error, run } = useAction();

  useEffect(() => {
    if (rec) { setOption(rec.recommendation); setDemand(rec.demand?.demandId || ""); }
  }, [rec]);

  if (loading && !rec) return <Panel><Spinner label="Scoring the options" /></Panel>;
  if (loadErr) return <ErrorNote>{loadErr.message}</ErrorNote>;
  if (!rec) return null;

  const override = option !== rec.recommendation || (option !== "Recycle" && demand !== (rec.demand?.demandId || ""));
  const demands = option === "Recycle" ? [] : rec.options[option]?.demands || [];
  const record = () => run("dec", async () => {
    await api(`/batteries/${bpid}/decision`, { method: "POST", json: { option, demandId: option === "Recycle" ? undefined : demand || undefined, justification: why } });
    onChange();
  });

  return (
    <Panel className="overflow-hidden">
      <div className="bg-ink px-5 py-5 text-white">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="text-sm text-white/70">Recommendation</p>
            <p className="cond text-5xl font-extrabold leading-none">{rec.recommendation}</p>
            <p className="mt-2 text-sm text-white/80">{rec.demand ? `${rec.demand.demandId}, ${rec.demand.useCase}, ${rec.demand.company} (${rec.demand.urgency} urgency)` : rec.reason ? `Reason: ${rec.reason}` : ""}</p>
          </div>
          <div className="text-right">
            <p className="text-sm text-white/70">Fitness score</p>
            <p className="cond text-5xl font-extrabold leading-none tabular-nums">{rec.score ?? "n/a"}</p>
            <p className="mt-2 text-sm text-white/70">threshold {rec.params.sMin}</p>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2">
          <label htmlFor="prof" className="text-sm text-white/70">Weights</label>
          <select id="prof" value={profile} onChange={(e) => setProfile(e.target.value)}
            className="h-8 rounded-md border border-white/20 bg-white/10 px-2 text-sm text-white">
            <option value="current" className="text-ink">Centre settings</option>
            <option value="default" className="text-ink">Default profile</option>
            <option value="safety-first" className="text-ink">Safety-first profile (what-if)</option>
          </select>
        </div>
      </div>

      <div className="grid gap-0 divide-y divide-line lg:grid-cols-2 lg:divide-x lg:divide-y-0">
        <div className="p-5">
          <h3 className="semi-cond mb-3 font-bold">Checks, in order</h3>
          <ol className="space-y-2">
            {rec.checks.map((c, i) => (
              <li key={c.name} className="flex gap-3 text-sm">
                <span className={clsx("grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-bold text-white", c.passed ? "bg-good" : c.name === "Module check" ? "bg-warn" : "bg-bad")}>{i + 1}</span>
                <span><span className="font-semibold">{c.name}</span> <span className="text-muted">{c.detail}</span></span>
              </li>
            ))}
          </ol>
          <h3 className="semi-cond mb-2 mt-5 font-bold">Options</h3>
          <ul className="space-y-1.5 text-sm">
            {OPTION_ORDER.map((o) => {
              const info = rec.options[o];
              return (
                <li key={o} className="flex items-start gap-2">
                  {info?.eligible ? <Check className="mt-0.5 h-4 w-4 shrink-0 text-good" /> : <X className="mt-0.5 h-4 w-4 shrink-0 text-muted" />}
                  <span><span className={clsx("font-semibold", !info?.eligible && "text-muted")}>{o}</span>{" "}
                    <span className="text-muted">{info?.eligible && info.demands.length ? info.demands.map((d) => d.demandId).join(", ") : info?.why}</span></span>
                </li>
              );
            })}
          </ul>
        </div>
        <div className="p-5">
          <h3 className="semi-cond mb-3 font-bold">Contribution of each criterion</h3>
          {rec.contributions.length === 0 ? <p className="text-sm text-muted">Not scored: the safety gate stopped the evaluation.</p> : (
            <ul className="space-y-2.5">
              {rec.contributions.map((c) => (
                <li key={c.key}>
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <span className={clsx("font-semibold", c.dropped && "text-muted line-through")}>{c.label}</span>
                    <span className="tabular-nums text-muted">{c.dropped ? "missing, dropped" : `${c.score}/10, w ${c.effectiveWeight}%`}</span>
                  </div>
                  <div className="mt-1 h-2 rounded-full bg-paper">
                    <div className="h-2 rounded-full bg-cell" style={{ width: `${(c.score ?? 0) * 10}%` }} />
                  </div>
                  <p className="mt-0.5 text-xs text-muted">{c.input}{!c.dropped && `, adds ${c.contribution} points`}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {decided ? (
        <div className="border-t border-line bg-good-tint p-5 text-sm">
          <p className="font-semibold text-good">Decision recorded: {decided.option}{decided.demandId ? ` via ${decided.demandId}` : ""}</p>
          <p className="mt-1">{decided.justification}</p>
          <p className="mt-1 text-muted">{decided.authorName}, {fmtDate(decided.decidedAt)}. The passport owner was notified.</p>
        </div>
      ) : decide && (
        <div className="space-y-3 border-t border-line p-5">
          <h3 className="semi-cond font-bold">Record the decision</h3>
          {!decide.allowed && <p className="text-sm text-muted first-letter:uppercase">{decide.reason}</p>}
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-paper p-1 sm:grid-cols-4" role="radiogroup" aria-label="Option">
            {OPTION_ORDER.map((o) => {
              const ok = o === "Recycle" || rec.options[o]?.eligible;
              return (
                <button key={o} role="radio" aria-checked={option === o} disabled={!ok}
                  onClick={() => { setOption(o); setDemand(rec.options[o]?.demands?.[0]?.demandId || ""); }}
                  className={clsx("rounded-md py-2 text-sm font-semibold disabled:opacity-40", option === o ? "bg-ink text-white" : "text-muted")}>{o}</button>
              );
            })}
          </div>
          {demands.length > 0 && (
            <div>
              <Label htmlFor="dem">Market demand</Label>
              <Select id="dem" value={demand} onChange={(e) => setDemand(e.target.value)}>
                {demands.map((d) => <option key={d.demandId} value={d.demandId}>{d.demandId}, {d.useCase}, min SOCE {d.minSoce}%, by {d.deadline}</option>)}
              </Select>
            </div>
          )}
          <div>
            <Label htmlFor="why">{override ? "Reason for choosing otherwise (required)" : "Justification (optional)"}</Label>
            <Textarea id="why" value={why} onChange={(e) => setWhy(e.target.value)} placeholder={override ? "Why the recommendation is not followed" : "Leave empty to store the engine's reason"} />
          </div>
          <ErrorNote>{error}</ErrorNote>
          <Button size="lg" onClick={record} busy={pending === "dec"} disabled={!decide.allowed || (override && why.trim().length < 5)}>
            {override ? `Record ${option} instead` : `Accept: record ${option}`}
          </Button>
        </div>
      )}
    </Panel>
  );
}
