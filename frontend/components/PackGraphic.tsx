"use client";

import clsx from "clsx";
import type { ModuleView } from "@/lib/types";
import { ratioTone } from "@/lib/format";

const MAX = 1.6; // visual ceiling: 160 % of the manufacturer limit
const FILL = { good: "bg-good", warn: "bg-warn", bad: "bg-bad", muted: "bg-line" } as const;

/**
 * The battery pack drawn as its five modules. Each cell fills with internal resistance
 * relative to the manufacturer limit (#74 x (1 + #75)); the dashed line is the limit.
 */
export function PackGraphic({ modules, selected, onSelect, compact }: {
  modules: ModuleView[]; selected?: number; onSelect?: (index: number) => void; compact?: boolean;
}) {
  const h = compact ? 88 : 148;
  return (
    <figure aria-label="Battery pack, internal resistance of each module against the manufacturer limit">
      <div className="flex items-stretch">
        <div className="relative flex flex-1 gap-1.5 rounded-pack border-2 border-ink p-1.5" style={{ height: h }}>
          <div className="pointer-events-none absolute inset-x-1.5 z-10 border-t-2 border-dashed border-ink/70"
            style={{ bottom: `calc(6px + ${(1 / MAX) * 100}% - ${(1 / MAX) * 12}px)` }} />
          {modules.map((m, i) => {
            const tone = ratioTone(m.ratio);
            const pct = m.ratio === null ? 0 : Math.min(m.ratio, MAX) / MAX;
            const severe = m.latestInspection?.severity === "Severe";
            const minor = m.latestInspection?.severity === "Minor";
            const Tag = onSelect ? "button" : "div";
            return (
              <Tag key={m.index} type={onSelect ? "button" : undefined} onClick={onSelect ? () => onSelect(m.index) : undefined}
                aria-label={`Module ${m.index}: ${m.ratio !== null ? Math.round(m.ratio * 100) + "% of limit" : "no value"}${m.faulty ? ", faulty" : ""}`}
                className={clsx("relative flex-1 overflow-hidden rounded-[5px] bg-paper",
                  onSelect && "cursor-pointer", selected === m.index && "ring-2 ring-cell ring-offset-2",
                  severe && "outline outline-2 outline-offset-[-2px] outline-bad")}>
                <div className={clsx("cell-fill absolute inset-x-0 bottom-0", FILL[tone])}
                  style={{ height: `${pct * 100}%`, animationDelay: `${i * 70}ms` }} />
                {(severe || minor) && (
                  <span className={clsx("absolute right-1 top-1 h-2.5 w-2.5 rounded-full border-2 border-white", severe ? "bg-bad" : "bg-warn")}
                    title={m.latestInspection?.description} />
                )}
              </Tag>
            );
          })}
        </div>
        <div className="my-auto h-1/3 w-2 rounded-r-md bg-ink" style={{ height: h / 3 }} aria-hidden />
      </div>
      <div className="mr-2 mt-2 grid gap-1.5 px-1.5" style={{ gridTemplateColumns: `repeat(${modules.length}, minmax(0, 1fr))` }}>
        {modules.map((m) => (
          <div key={m.index} className="text-center leading-tight">
            <div className="cond text-base font-bold">M{m.index}</div>
            <div className={clsx("text-sm font-semibold tabular-nums", m.faulty ? "text-bad" : "text-muted")}>
              {m.ratio !== null ? `${Math.round(m.ratio * 100)}%` : "n/a"}
            </div>
          </div>
        ))}
      </div>
      {!compact && (
        <figcaption className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
          <span className="inline-flex items-center gap-1.5"><span className="w-5 border-t-2 border-dashed border-ink/70" /> manufacturer limit (100%)</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-bad" /> above the limit, faulty</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-warn" /> minor defect seen</span>
          <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-full bg-bad" /> severe defect seen</span>
        </figcaption>
      )}
    </figure>
  );
}

export function SoceMeter({ value, marks = [60, 70, 85] }: { value: number | null; marks?: number[] }) {
  const tone = value === null ? "muted" : value >= 80 ? "good" : value >= 65 ? "warn" : "bad";
  return (
    <div>
      <div className="relative h-3 overflow-hidden rounded-full bg-paper">
        <div className={clsx("h-full rounded-full", FILL[tone])} style={{ width: `${value ?? 0}%` }} />
        {marks.map((m) => <span key={m} className="absolute top-0 h-full w-px bg-ink/30" style={{ left: `${m}%` }} />)}
      </div>
      <div className="relative mt-1 h-4 text-[11px] text-muted">
        {marks.map((m) => <span key={m} className="absolute -translate-x-1/2" style={{ left: `${m}%` }}>{m}</span>)}
      </div>
    </div>
  );
}
