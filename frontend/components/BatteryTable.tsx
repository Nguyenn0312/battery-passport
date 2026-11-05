"use client";

import clsx from "clsx";
import Link from "next/link";
import { healthTone } from "@/lib/format";
import type { BatteryRow } from "@/lib/types";
import { Badge, Empty } from "./ui";

const STAGE_TONE: Record<string, "good" | "warn" | "bad" | "cell" | "ink" | "muted"> = {
  IN_SERVICE: "good", AWAITING_CLIENT: "warn", AWAITING_OWNER: "warn", WASTE: "bad", REMOVED: "bad", IN_TRANSFER: "warn", AT_CENTRE: "cell", DECIDED: "ink",
};

export function BatteryTable({ rows, columns, empty = "No battery here yet" }: {
  rows: BatteryRow[]; columns: ("location" | "qr" | "soce" | "decision" | "inspected")[]; empty?: string;
}) {
  if (!rows.length) return <Empty title={empty} />;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="border-b border-line text-left text-muted">
            <th className="px-5 py-2.5 font-semibold">Passport</th>
            <th className="px-3 py-2.5 font-semibold">Model</th>
            <th className="px-3 py-2.5 font-semibold">Stage</th>
            {columns.includes("location") && <th className="px-3 py-2.5 font-semibold">Location</th>}
            {columns.includes("soce") && <th className="px-3 py-2.5 text-right font-semibold">SOCE</th>}
            {columns.includes("inspected") && <th className="px-3 py-2.5 text-right font-semibold">Inspected</th>}
            {columns.includes("decision") && <th className="px-3 py-2.5 font-semibold">Decision</th>}
            {columns.includes("qr") && <th className="px-5 py-2.5 font-semibold">QR label</th>}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((r) => {
            const tone = healthTone(r.soce);
            return (
              <tr key={r.batteryPassportId} className="hover:bg-paper/60">
                <td className="px-5 py-2.5">
                  <Link href={`/p/${encodeURIComponent(r.batteryPassportId)}`} className="cond text-lg font-bold hover:text-cell">{r.batteryPassportId}</Link>
                </td>
                <td className="px-3 py-2.5 font-medium">{r.model}{r.model?.includes(r.chemistry) ? "" : <span className="font-normal text-muted"> {r.chemistry}</span>}</td>
                <td className="whitespace-nowrap px-3 py-2.5"><Badge tone={STAGE_TONE[r.stage] || "muted"}>{r.stageLabel}</Badge>{r.openRequest && <span className="ml-1.5 text-xs font-semibold text-warn">request waiting</span>}</td>
                {columns.includes("location") && <td className="whitespace-nowrap px-3 py-2.5 text-muted">{r.location}</td>}
                {columns.includes("soce") && (
                  <td className="px-3 py-2.5 text-right">
                    <span className={clsx("font-semibold tabular-nums", tone === "good" && "text-good", tone === "warn" && "text-warn", tone === "bad" && "text-bad")}>{r.soce ?? ""}%</span>
                  </td>
                )}
                {columns.includes("inspected") && <td className="px-3 py-2.5 text-right tabular-nums">{r.inspected ?? 0}/5</td>}
                {columns.includes("decision") && <td className="px-3 py-2.5">{r.decision ? <Badge tone="ink">{r.decision}</Badge> : r.status === "Waste" ? <span className="text-muted">Pending</span> : null}</td>}
                {columns.includes("qr") && <td className="whitespace-nowrap px-5 py-2.5 text-muted">{r.qrIssuedAt ? "Issued" : "Not issued"}</td>}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
