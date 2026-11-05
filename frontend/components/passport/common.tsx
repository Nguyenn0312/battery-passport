"use client";

import clsx from "clsx";
import { ExternalLink, ShieldCheck, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { ATTRIBUTE_LABEL, EVENT_LABEL, fmtDate, fmtValue, SOURCE_LABEL } from "@/lib/format";
import type { EventItem, Field, Measurement, PassportView } from "@/lib/types";
import { Badge, Button, Empty, Panel, PanelHead } from "../ui";

export function getField(v: PassportView, key: string): Field | undefined {
  for (const s of v.sections) for (const f of s.fields) if (f.key === key) return f;
  return undefined;
}

export function num(v: PassportView, key: string): number | null {
  const f = getField(v, key);
  return typeof f?.value === "number" ? f.value : null;
}

function Value({ f }: { f: Field }) {
  const v = f.value;
  if (f.kind === "url" && typeof v === "string" && v.startsWith("http")) {
    return <a href={v} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 break-all font-semibold text-cell hover:underline">
      {v.replace(/^https?:\/\//, "")} <ExternalLink className="h-3.5 w-3.5 shrink-0" /></a>;
  }
  if (f.kind === "date") return <>{fmtDate(String(v ?? ""), false) || "Not provided"}</>;
  return <>{fmtValue(v, f.unit)}</>;
}

export function DataSections({ view }: { view: PassportView }) {
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      {view.sections.map((s) => (
        <Panel key={s.id}>
          <PanelHead title={s.title} />
          <dl className="divide-y divide-line">
            {s.fields.map((f) => (
              <div key={f.key} className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)] gap-3 px-5 py-2.5">
                <dt className="text-sm text-muted">
                  {f.label} <span className="text-xs text-muted/70">{f.attr}</span>
                </dt>
                <dd className="text-sm font-medium">
                  <Value f={f} />
                  {f.source !== "Passport" && (
                    <span className="mt-0.5 block text-xs font-normal text-muted">
                      {SOURCE_LABEL[f.source] || f.source}{f.author && f.source !== "BMS" ? `, ${f.author}` : ""}{f.at ? `, ${fmtDate(f.at)}` : ""}
                    </span>
                  )}
                </dd>
              </div>
            ))}
          </dl>
        </Panel>
      ))}
    </div>
  );
}

const SRC_TONE: Record<string, "cell" | "warn" | "ink" | "muted"> = { BMS: "muted", GARAGE: "warn", SORTING_CENTER: "cell" };

export function MeasurementTable({ items }: { items: Measurement[] }) {
  if (!items.length) return <Empty title="No measurement yet" />;
  const rows = [...items].reverse();
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-line text-left text-muted">
            <th className="px-5 py-2 font-semibold">Value</th>
            <th className="px-3 py-2 font-semibold">Module</th>
            <th className="px-3 py-2 font-semibold">Reading</th>
            <th className="px-3 py-2 font-semibold">Source</th>
            <th className="px-3 py-2 font-semibold">Author</th>
            <th className="px-5 py-2 font-semibold">When</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((m) => (
            <tr key={m.measurementId}>
              <td className="px-5 py-2">{ATTRIBUTE_LABEL[m.attribute] || m.attribute} <span className="text-xs text-muted">{m.attributeId}</span></td>
              <td className="px-3 py-2">{m.moduleIndex ? `M${m.moduleIndex}` : "Pack"}</td>
              <td className="px-3 py-2 font-semibold tabular-nums">
                {m.attribute === "resistanceIncrease" ? `+${fmtValue(m.value)}%` : fmtValue(m.value, m.unit)}
                {m.measuredOhms ? <span className="ml-1 font-normal text-muted">({m.measuredOhms} Ω)</span> : null}
              </td>
              <td className="px-3 py-2"><Badge tone={SRC_TONE[m.source] || "muted"}>{SOURCE_LABEL[m.source] || m.source}</Badge></td>
              <td className="px-3 py-2 text-muted">{m.author || ""}</td>
              <td className="px-5 py-2 text-muted">{fmtDate(m.measuredAt)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function EventLog({ bpid, events, canVerify }: { bpid: string; events: EventItem[]; canVerify: boolean }) {
  const [result, setResult] = useState<{ valid: boolean; length: number; firstBrokenEvent?: { seq: number; type: string; problem: string } | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const verify = async () => {
    setBusy(true);
    try {
      setResult(await api(`/batteries/${encodeURIComponent(bpid)}/verify`));
    } finally {
      setBusy(false);
    }
  };
  const broken = result && !result.valid ? result.firstBrokenEvent?.seq : undefined;
  const rows = [...events].reverse();
  return (
    <Panel>
      <PanelHead title="Event log" hint="Every change writes one event. Each event hash covers its content and the previous hash."
        right={canVerify ? <Button variant="secondary" size="sm" busy={busy} onClick={verify}>Verify the chain</Button> : undefined} />
      {result && (
        <div className={clsx("flex items-start gap-2 border-b border-line px-5 py-3 text-sm", result.valid ? "bg-good-tint text-good" : "bg-bad-tint text-bad")}>
          {result.valid ? <ShieldCheck className="mt-0.5 h-4 w-4" /> : <ShieldAlert className="mt-0.5 h-4 w-4" />}
          <span className="font-semibold">
            {result.valid ? `Chain intact: ${result.length} events recomputed.` :
              `Event ${result.firstBrokenEvent?.seq} (${EVENT_LABEL[result.firstBrokenEvent?.type || ""] || result.firstBrokenEvent?.type}) is the first broken one: ${result.firstBrokenEvent?.problem}.`}
          </span>
        </div>
      )}
      <ol className="max-h-[520px] divide-y divide-line overflow-y-auto">
        {rows.map((e) => (
          <li key={e.seq} className={clsx("grid grid-cols-[3rem_minmax(0,1fr)] gap-2 px-5 py-2.5 text-sm", broken === e.seq && "bg-bad-tint")}>
            <span className="cond text-base font-bold text-muted">{e.seq}</span>
            <div className="min-w-0">
              <p className="font-semibold">{EVENT_LABEL[e.type] || e.type}
                {e.data && typeof e.data.attribute === "string" && <span className="font-normal text-muted"> {ATTRIBUTE_LABEL[e.data.attribute] || e.data.attribute}{e.data.moduleIndex ? ` M${e.data.moduleIndex}` : ""}: {String(e.data.value)}</span>}
                {e.data && typeof e.data.option === "string" && <span className="font-normal text-muted"> {e.data.option}</span>}
              </p>
              <p className="text-xs text-muted">{fmtDate(e.at)}{e.actorName ? `, ${e.actorName}` : e.actorRole ? `, ${e.actorRole}` : ""}
                {e.hash && <span className="ml-2 break-all text-muted/70">hash {e.hash.slice(0, 12)}</span>}</p>
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  );
}
