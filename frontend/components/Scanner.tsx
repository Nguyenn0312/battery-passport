"use client";

import { Camera, Keyboard } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { bpidFromScan } from "@/lib/api";
import { Button, ErrorNote, Input } from "./ui";

/** In-app scanner (html5-qrcode). The camera needs HTTPS or localhost. */
export function Scanner() {
  const router = useRouter();
  const [on, setOn] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manual, setManual] = useState("");
  const scanner = useRef<{ stop: () => Promise<void>; clear: () => void } | null>(null);

  useEffect(() => {
    if (!on) return;
    let cancelled = false;
    (async () => {
      try {
        const { Html5Qrcode } = await import("html5-qrcode");
        if (cancelled) return;
        const s = new Html5Qrcode("qr-reader");
        scanner.current = s as unknown as { stop: () => Promise<void>; clear: () => void };
        await s.start({ facingMode: "environment" }, { fps: 10, qrbox: { width: 240, height: 240 } }, (text) => {
          const bpid = bpidFromScan(text);
          if (bpid) {
            s.stop().catch(() => {});
            router.push(`/p/${encodeURIComponent(bpid)}`);
          } else {
            setError("This QR code is not a battery passport label.");
          }
        }, () => {});
      } catch (e) {
        setError(`Camera unavailable: ${(e as Error).message || e}. Use HTTPS (ngrok) or type the identifier.`);
        setOn(false);
      }
    })();
    return () => {
      cancelled = true;
      scanner.current?.stop().catch(() => {});
    };
  }, [on, router]);

  return (
    <div className="space-y-4">
      <div className="overflow-hidden rounded-xl border-2 border-dashed border-line bg-white">
        <div id="qr-reader" className={on ? "min-h-[280px]" : "hidden"} />
        {!on && (
          <div className="grid place-items-center gap-3 px-6 py-12 text-center">
            <Camera className="h-10 w-10 text-muted" />
            <p className="max-w-xs text-sm text-muted">Point the camera at the label on the battery pack.</p>
            <Button size="lg" onClick={() => { setError(null); setOn(true); }}>Start camera</Button>
          </div>
        )}
      </div>
      <ErrorNote>{error}</ErrorNote>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); const id = bpidFromScan(manual) || manual.trim(); if (id) router.push(`/p/${encodeURIComponent(id)}`); }}>
        <label htmlFor="manual" className="sr-only">Passport identifier</label>
        <Input id="manual" value={manual} onChange={(e) => setManual(e.target.value)} placeholder="or type BP-0001" />
        <Button type="submit" variant="secondary"><Keyboard className="h-4 w-4" /> Open</Button>
      </form>
    </div>
  );
}
