"use client";

import { AppShell } from "@/components/AppShell";
import { Scanner } from "@/components/Scanner";

export default function ScanPage() {
  return (
    <AppShell>
      <div className="mx-auto max-w-md">
        <h1 className="cond mb-1 text-4xl font-extrabold">Scan a battery</h1>
        <p className="mb-5 text-sm text-muted">The label holds only the passport link. What you see next depends on your role and on where the battery is.</p>
        <Scanner />
      </div>
    </AppShell>
  );
}
