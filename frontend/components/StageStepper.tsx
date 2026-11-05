import clsx from "clsx";
import { Check } from "lucide-react";

const STEPS = [
  { code: "IN_SERVICE", label: "In service", who: "Original" },
  { code: "AWAITING_CLIENT", label: "Client consent", who: "Client answers" },
  { code: "AWAITING_OWNER", label: "Awaiting owner", who: "Garage reported" },
  { code: "WASTE", label: "Waste", who: "Owner approved" },
  { code: "REMOVED", label: "Removed", who: "Garage" },
  { code: "IN_TRANSFER", label: "In transfer", who: "Owner sent" },
  { code: "AT_CENTRE", label: "At sorting centre", who: "Waste confirmed" },
  { code: "DECIDED", label: "Decision", who: "Challenge 3" },
];

/** The battery lifecycle is a real sequence, so it is numbered. */
export function StageStepper({ stage }: { stage: string }) {
  const current = Math.max(0, STEPS.findIndex((s) => s.code === stage));
  return (
    <ol className="grid grid-cols-8 gap-1" aria-label="Lifecycle">
      {STEPS.map((s, i) => {
        const done = i < current;
        const now = i === current;
        return (
          <li key={s.code} className="min-w-0" aria-current={now ? "step" : undefined}>
            <div className={clsx("h-1.5 rounded-full", done ? "bg-cell" : now ? "bg-ink" : "bg-line")} />
            <div className="mt-2 flex items-center gap-1.5">
              <span className={clsx("grid h-5 w-5 shrink-0 place-items-center rounded-full text-[11px] font-bold",
                done ? "bg-cell text-white" : now ? "bg-ink text-white" : "bg-paper text-muted")}>
                {done ? <Check className="h-3 w-3" /> : i + 1}
              </span>
              <span className={clsx("hidden truncate text-xs font-semibold md:inline", now ? "text-ink" : "text-muted")}>{s.label}</span>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
