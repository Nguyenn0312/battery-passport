"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { Button, ErrorNote, Input, Label, Panel } from "@/components/ui";
import { HOME, useAuth } from "@/lib/auth";
import { useApi } from "@/lib/hooks";

interface Demo { email: string; role: string; name: string; org?: string }
const ROLE_NAME: Record<string, string> = { owner: "Passport owner", garage: "Garage", client: "Client", sorting: "Sorting centre" };

function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const next = useSearchParams().get("next");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { data: demos } = useApi<Demo[]>("/auth/demo-accounts");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const u = await login(email, password);
      router.replace(next && next.startsWith("/") && next !== "/login" ? next : HOME[u.role]);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto grid max-w-4xl gap-6 md:grid-cols-[1fr_1.1fr]">
      <Panel className="p-6">
        <h1 className="cond text-4xl font-extrabold">Log in</h1>
        <p className="mt-1 text-sm text-muted">Your role and organisation decide what you see on each passport.</p>
        <form onSubmit={submit} className="mt-6 space-y-4">
          <div>
            <Label htmlFor="email">Email</Label>
            <Input id="email" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </div>
          <div>
            <Label htmlFor="password">Password</Label>
            <Input id="password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </div>
          <ErrorNote>{error}</ErrorNote>
          <Button type="submit" busy={busy} className="w-full" size="lg">Log in</Button>
        </form>
      </Panel>
      <Panel className="p-6">
        <h2 className="semi-cond text-lg font-bold">Test accounts</h2>
        <p className="mt-1 text-sm text-muted">Every account uses the password <code className="rounded bg-paper px-1.5 py-0.5 font-semibold text-ink">demo1234</code>. Pick one to fill the form.</p>
        <ul className="mt-4 divide-y divide-line">
          {(demos || []).map((d) => (
            <li key={d.email}>
              <button type="button" onClick={() => { setEmail(d.email); setPassword("demo1234"); }}
                className="flex w-full items-center justify-between gap-3 py-2.5 text-left hover:text-cell">
                <span>
                  <span className="block font-semibold">{ROLE_NAME[d.role]}{d.org ? `, ${d.org}` : ""}</span>
                  <span className="block text-sm text-muted">{d.email}</span>
                </span>
                <span className="text-sm text-muted">{d.name}</span>
              </button>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

export default function LoginPage() {
  return (
    <AppShell>
      <Suspense>
        <LoginForm />
      </Suspense>
    </AppShell>
  );
}
