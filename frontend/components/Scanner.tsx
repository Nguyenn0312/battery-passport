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
  type Reader = { isScanning: boolean; stop: () => Promise<void>; clear: () => void };
  const scanner = useRef<Reader | null>(null);
  const handled = useRef(false);

  // html5-qrcode throws synchronously when stop() is called on a reader that is not
  // scanning (already stopped, or still starting), so every stop goes through here.
  const safeStop = async () => {
    const s = scanner.current;
    scanner.current = null;
    if (!s) return;
    try {
      if (s.isScanning) await s.stop();
    } catch {
      /* already stopped */
    }
    try {
      s.clear();
    } catch {
      /* element already gone */
    }
  };

  useEffect(() => {
    if (!on) return;
    let cancelled = false;
    handled.current = false;
    (async () => {
      try {
        const { Html5Qrcode } = await import("html5-qrcode");
        if (cancelled) return;
        const s = new Html5Qrcode("qr-reader", { verbose: false });
        scanner.current = s as unknown as Reader;
        await s.start({ facingMode: "environment" }, { fps: 10, qrbox: { width: 240, height: 240 } }, (text) => {
          if (handled.current) return; // the callback can fire several times before the camera stops
          const bpid = bpidFromScan(text);
          if (!bpid) {
            setError("This QR code is not a battery passport label.");
            return;
          }
          handled.current = true;
          safeStop().finally(() => router.push(`/p/${encodeURIComponent(bpid)}`));
        }, () => {});
        if (cancelled) safeStop(); // left the page while the camera was starting
      } catch (e) {
        if (cancelled) return;
        const msg = e instanceof Error ? e.message : String(e);
        setError(`Camera unavailable: ${msg}. Allow camera access, use the HTTPS link, or type the identifier.`);
        setOn(false);
      }
    })();
    return () => {
      cancelled = true;
      safeStop();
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
