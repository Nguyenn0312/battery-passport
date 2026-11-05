"use client";

import * as Slider from "@radix-ui/react-slider";
import clsx from "clsx";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Button, ErrorNote, Input, Label, Panel, PanelHead, Spinner } from "@/components/ui";
import { api } from "@/lib/api";
import { useAction, useApi } from "@/lib/hooks";

interface Criterion { key: string; label: string; inputs: string; rule: string; weight: number }
interface Cfg { criteria: Criterion[]; params: Record<string, number>; profiles: Record<string, Record<string, number>> }

export default function CriteriaPage() {
  const { data, reload } = useApi<Cfg>("/decision-criteria");
  const [w, setW] = useState<Record<string, number>>({});
  const [p, setP] = useState<Record<string, number>>({});
  const [saved, setSaved] = useState(false);
  const { pending, error, run } = useAction();

  useEffect(() => {
    if (data) {
      setW(Object.fromEntries(data.criteria.map((c) => [c.key, c.weight])));
      setP({ sMin: data.params.sMin, maxFaultyRemanufacture: data.params.maxFaultyRemanufacture, tempLimit: data.params.tempLimit });
    }
  }, [data]);

  const total = Object.values(w).reduce((a, b) => a + b, 0);
  const save = () => run("save", async () => {
    await api("/decision-criteria", { method: "PUT", json: { weights: w, params: p } });
    setSaved(true); setTimeout(() => setSaved(false), 2500); reload();
  });

  return (
    <AppShell requireRole="sorting">
      <div className="mx-auto max-w-3xl space-y-5">
        <div>
          <h1 className="cond text-5xl font-extrabold leading-none">Decision criteria</h1>
          <p className="mt-2 text-muted">S = 10 &times; &Sigma;(w &times; s) / &Sigma;w, from 0 to 100. Every rule and bound is data: change it here, the next recommendation uses it.</p>
        </div>
        {!data ? <Spinner /> : (
          <>
            <Panel>
              <PanelHead title="Weights" hint="They must add up to 100%."
                right={<span className={clsx("cond text-3xl font-extrabold tabular-nums", Math.abs(total - 100) < 0.01 ? "text-good" : "text-bad")}>{total}%</span>} />
              <div className="flex flex-wrap gap-2 border-b border-line px-5 py-3">
                <span className="self-center text-sm text-muted">Presets</span>
                <Button size="sm" variant="secondary" onClick={() => setW({ ...data.profiles["default"] })}>Default</Button>
                <Button size="sm" variant="secondary" onClick={() => setW({ ...data.profiles["safety-first"] })}>Safety first</Button>
              </div>
              <ul className="divide-y divide-line">
                {data.criteria.map((c) => (
                  <li key={c.key} className="grid gap-2 px-5 py-4 sm:grid-cols-[1fr_14rem_3.5rem] sm:items-center">
                    <div>
                      <p className="font-semibold">{c.label}</p>
                      <p className="text-xs text-muted">{c.inputs}. {c.rule}.</p>
                    </div>
                    <Slider.Root className="relative flex h-5 w-full touch-none items-center" min={0} max={50} step={5}
                      value={[w[c.key] ?? 0]} onValueChange={([v]) => setW({ ...w, [c.key]: v })} aria-label={`${c.label} weight`}>
                      <Slider.Track className="relative h-1.5 grow rounded-full bg-paper"><Slider.Range className="absolute h-full rounded-full bg-cell" /></Slider.Track>
                      <Slider.Thumb className="block h-5 w-5 rounded-full border-2 border-cell bg-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cell/40" />
                    </Slider.Root>
                    <span className="text-right font-bold tabular-nums">{w[c.key] ?? 0}%</span>
                  </li>
                ))}
              </ul>
            </Panel>
            <Panel>
              <PanelHead title="Parameters" />
              <div className="grid gap-4 p-5 sm:grid-cols-3">
                <div><Label htmlFor="smin">Minimum score S_min</Label><Input id="smin" type="number" value={p.sMin ?? ""} onChange={(e) => setP({ ...p, sMin: Number(e.target.value) })} /></div>
                <div><Label htmlFor="mf">Max faulty modules to remanufacture</Label><Input id="mf" type="number" value={p.maxFaultyRemanufacture ?? ""} onChange={(e) => setP({ ...p, maxFaultyRemanufacture: Number(e.target.value) })} /></div>
                <div><Label htmlFor="tl">Temperature limit (°C)</Label><Input id="tl" type="number" value={p.tempLimit ?? ""} onChange={(e) => setP({ ...p, tempLimit: Number(e.target.value) })} /></div>
              </div>
            </Panel>
            <ErrorNote>{error}</ErrorNote>
            <div className="flex items-center gap-3">
              <Button size="lg" onClick={save} busy={pending === "save"}>Save criteria</Button>
              {saved && <span className="font-semibold text-good">Criteria saved</span>}
              {Math.abs(total - 100) >= 0.01 && <span className="text-sm text-bad">The API refuses weights that do not add up to 100%.</span>}
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
