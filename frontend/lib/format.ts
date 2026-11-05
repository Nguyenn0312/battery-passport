export function fmtDate(iso?: string | null, withTime = true): string {
  if (!iso) return "";
  if (/^\d{4}-\d{2}$/.test(iso)) {
    const [y, m] = iso.split("-").map(Number);
    return new Date(y, m - 1, 1).toLocaleDateString("en-GB", { month: "short", year: "numeric" });
  }
  const d = new Date(iso);
  if (isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", withTime
    ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }
    : { day: "numeric", month: "short", year: "numeric" });
}

export function fmtValue(v: unknown, unit?: string | null): string {
  if (v === null || v === undefined || v === "") return "Not provided";
  if (typeof v === "number") {
    const s = Math.abs(v) >= 1000 ? v.toLocaleString("en-GB", { maximumFractionDigits: 0 })
      : v.toLocaleString("en-GB", { maximumFractionDigits: 4 });
    return unit ? `${s} ${unit}` : s;
  }
  return unit ? `${String(v)} ${unit}` : String(v);
}

export function healthTone(soce?: number | null): "good" | "warn" | "bad" | "muted" {
  if (soce === null || soce === undefined) return "muted";
  if (soce >= 80) return "good";
  if (soce >= 65) return "warn";
  return "bad";
}

export function ratioTone(r?: number | null): "good" | "warn" | "bad" | "muted" {
  if (r === null || r === undefined) return "muted";
  if (r > 1) return "bad";
  if (r > 0.75) return "warn";
  return "good";
}

export const SOURCE_LABEL: Record<string, string> = {
  BMS: "BMS",
  GARAGE: "Garage",
  SORTING_CENTER: "Sorting centre",
  Passport: "Passport",
  "Owner revision": "Owner revision",
};

export const EVENT_LABEL: Record<string, string> = {
  SEEDED: "Passport imported",
  QR_ISSUED: "QR code issued",
  QR_REISSUED: "QR code reissued",
  ACCIDENT_DECLARED: "Accident declared",
  MEASUREMENT_RECORDED: "Measurement recorded",
  STATUS_CHANGE_REQUESTED: "Waste requested by the garage",
  CLIENT_CONSENT_GIVEN: "Client agreed to Waste",
  CLIENT_CONSENT_REFUSED: "Client kept the battery",
  STATUS_CHANGE_APPROVED: "Status changed to Waste",
  STATUS_CHANGED: "Status changed to Waste",
  STATUS_CHANGE_REJECTED: "Waste request rejected",
  BATTERY_REMOVED: "Battery removed",
  TRANSFER_CREATED: "Sent to a sorting centre",
  BATTERY_RECEIVED: "Received at the sorting centre",
  INSPECTION_RECORDED: "Module inspected",
  DECISION_RECORDED: "Decision recorded",
  STATIC_DATA_UPDATED: "Static data revised",
};

export const ATTRIBUTE_LABEL: Record<string, string> = {
  soce: "SOCE",
  remainingCapacity: "Remaining capacity",
  soc: "State of charge",
  remainingPower: "Remaining power",
  cycles: "Cycles",
  tempAvg: "Avg temperature",
  tempMin: "Min temperature",
  tempMax: "Max temperature",
  deepDischargeEvents: "Deep discharges",
  overchargeEvents: "Overcharges",
  accidentInfo: "Accident info",
  resistanceIncrease: "Resistance increase",
};
