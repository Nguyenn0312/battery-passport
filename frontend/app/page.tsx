"use client";

import { QrCode, Search } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Button, Input } from "@/components/ui";
import { bpidFromScan } from "@/lib/api";
import { HOME, useAuth } from "@/lib/auth";

const ROLES = [
  { name: "Garage", device: "Tablet", text: "Scans the QR code, reads the BMS data module by module, records its own measurements and reports the fault." },
  { name: "Passport owner", device: "Desktop", text: "The manufacturer. Issues the QR labels, is informed when a battery becomes Waste and sends it to a sorting centre." },
  { name: "Sorting centre", device: "Mobile", text: "Confirms reception, inspects the five modules and records a Reuse, Remanufacture, Repurpose or Recycle decision." },
  { name: "Client", device: "Mobile", text: "Owns the car. Sees the health, warranty and status of their battery, declares accidents and decides whether it goes to waste." },
];

export default function Home() {
  const { user, ready } = useAuth();
  const router = useRouter();
  const [id, setId] = useState("");

  useEffect(() => {
    if (ready && user) router.replace(HOME[user.role]);
  }, [ready, user, router]);

  const open = (e: React.FormEvent) => {
    e.preventDefault();
    const bpid = bpidFromScan(id) || id.trim();
    if (bpid) router.push(`/p/${encodeURIComponent(bpid)}`);
  };

  return (
    <AppShell>
      <section className="grid gap-10 py-6 lg:grid-cols-[1.1fr_1fr] lg:items-center lg:py-14">
        <div>
          <h1 className="cond text-5xl font-extrabold leading-[0.95] sm:text-7xl">Every battery carries its own record.</h1>
          <p className="mt-5 max-w-xl text-lg text-muted">
            Scan the label on a pack, or type its passport identifier, to see what it is made of, how healthy it is and where it is going next.
            Each role sees only its own share of the data.
          </p>
          <form onSubmit={open} className="mt-8 flex max-w-xl flex-col gap-2 sm:flex-row">
            <label htmlFor="bpid" className="sr-only">Passport identifier</label>
            <Input id="bpid" value={id} onChange={(e) => setId(e.target.value)} placeholder="BP-0001" className="h-12 text-lg" />
            <Button type="submit" size="lg"><Search className="h-5 w-5" /> Open passport</Button>
            <Link href="/scan" className="inline-flex h-12 items-center justify-center gap-2 rounded-lg border border-line bg-white px-5 font-semibold hover:border-ink/40">
              <QrCode className="h-5 w-5" /> Scan
            </Link>
          </form>
          <p className="mt-4 text-sm text-muted">Working for a garage, a sorting centre or the manufacturer? <Link href="/login" className="font-semibold text-cell underline-offset-2 hover:underline">Log in</Link> to see your view.</p>
        </div>
        <ol className="space-y-3">
          {ROLES.map((r, i) => (
            <li key={r.name} className="flex gap-4 rounded-xl border border-line bg-white p-4">
              <span className="cond grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-ink text-xl font-bold text-white">{i + 1}</span>
              <div>
                <p className="font-bold">{r.name} <span className="font-normal text-muted">on {r.device.toLowerCase()}</span></p>
                <p className="mt-0.5 text-sm text-muted">{r.text}</p>
              </div>
            </li>
          ))}
        </ol>
      </section>
    </AppShell>
  );
}
