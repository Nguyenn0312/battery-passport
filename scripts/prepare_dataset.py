"""Turn the team's Excel workbook into clean UTF-8 CSV files for the seed script.

Follows "Dataset preparation before import" of the system design:
  * UTF-8 output, dot as decimal separator everywhere
  * three added columns: model (in the dump), location (organisation), client
  * multi-value cells split into one column each (#74, #75 x5, #59-#61, #84, #91/#92)
  * one inspection row per module (NEW-01)
  * NEW-03 weights  -> decision_criteria.csv   (shared configuration)
  * NEW-02 demands  -> market_demand.csv       (shared configuration)
  * NEW-04 is NOT imported as data: it only becomes expected_results.csv (test oracle)
  * BP-0007 NEW-02 fixed: SOCE 86% meets every threshold, Recycle comes from the safety rule

Usage:  python scripts/prepare_dataset.py [path/to/workbook.xlsx]
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DEFAULT_XLSX = DATA / "source" / "Battery_Passport_Stakeholder_Access_Matrix_Challenge3_V4.xlsx"

# Added columns (team assumptions, see README "Seed data")
LOCATION = {f"BP-{i:04d}": "garage-01" for i in (1, 2, 3)}
LOCATION["BP-0004"] = "garage-02"
LOCATION.update({f"BP-{i:04d}": "sorting-01" for i in range(5, 13)})
CLIENT = {"BP-0001": "client-01", "BP-0004": "client-02"}

MODELS = {
    "MOD-NMC75": "Voltara EV-75 NMC811",
    "MOD-LFP60": "Voltara EV-60 LFP",
    "MOD-LMT05": "Voltara LMT-0.5 NMC622",
}

CATEGORY = {"Electric vehicle battery": "EV", "Light means of transport battery": "LMT"}


def num(text: str) -> float:
    return float(str(text).replace(",", ".").replace("−", "-").strip())


def split_materials(text: str) -> dict[str, str]:
    """'Cathode: Nickel 48%, Cobalt 6%. Anode: Graphite 95%...' -> {'cathode': 'Nickel:48;Cobalt:6', ...}"""
    out = {"cathode": "", "anode": "", "electrolyte": ""}
    for part in re.findall(r"(Cathode|Anode|Electrolyte):\s*([^.]*(?:\.\d[^.]*)*)\.", text):
        name, body = part
        items = []
        for m in re.finditer(r"([A-Za-z][A-Za-z0-9 ()]*?)\s+(\d+(?:\.\d+)?)%", body):
            items.append(f"{m.group(1).strip()}:{m.group(2)}")
        out[name.lower()] = ";".join(items)
    return out


def parse_inspection(bpid: str, text: str) -> list[dict]:
    date_match = re.search(r"(\d{4}-\d{2}-\d{2})", text or "")
    if not date_match:
        return []
    date = date_match.group(1)
    rows = {i: {"batteryPassportId": bpid, "moduleIndex": i, "severity": "None",
                "description": "No visible defect", "inspectedAt": date} for i in range(1, 6)}
    for m in re.finditer(r"M(\d)\s+(Minor|Severe):\s*([^;]+?)(?:;|$)", text):
        idx = int(m.group(1))
        rows[idx]["severity"] = m.group(2)
        rows[idx]["description"] = m.group(3).strip().rstrip(".")
    return list(rows.values())


def main(xlsx: Path) -> None:
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    ws = wb["Dataset"]
    header = [c.value for c in ws[1]]
    col = {h.split(" ")[0]: i for i, h in enumerate(header) if h}

    batteries, inspections, expected = [], [], []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row[0]:
            continue
        g = lambda key: row[col[key]]  # noqa: E731
        bpid = str(g("#1")).strip()
        model_id = re.search(r"(MOD-[A-Z0-9]+)", g("#36")).group(1)
        r74 = re.findall(r"\d+(?:\.\d+)?", str(g("#74")))
        incs = {int(m.group(1)): m.group(2) for m in re.finditer(r"M(\d)\s*\+(\d+(?:\.\d+)?)%", str(g("#75")))}
        volts = [v.strip() for v in str(g("#59-61")).split("/")]
        temps = dict(re.findall(r"(avg|min|max)\s*(-?\d+(?:\.\d+)?)", str(g("#84"))))
        deep, over = [v.strip() for v in str(g("#91-92")).split("/")]
        mats = split_materials(str(g("#33")))
        manu = str(g("#4"))
        manu_name = manu.split(",")[0].strip()
        manu_email = (re.search(r"[\w.+-]+@[\w.-]+", manu) or [None])[0] if re.search(r"@", manu) else ""
        manu_address = manu.split(",", 1)[1].split("–")[0].strip() if "," in manu else ""
        accident = str(g("#93") or "").strip()

        batteries.append({
            "batteryPassportId": bpid,
            "batteryId": g("#2"),
            "manufacturerName": manu_name,
            "manufacturerAddress": manu_address,
            "manufacturerEmail": manu_email,
            "manufacturingDate": g("#6"),
            "putIntoServiceDate": g("#7") or "",
            "warrantyUntil": g("#8"),
            "category": CATEGORY[g("#9")],
            "categoryLabel": g("#9"),
            "status": g("#11"),
            "carbonFootprint": num(g("#19")),
            "carbonFootprintClass": g("#24"),
            "chemistry": g("#31"),
            "criticalRawMaterials": g("#32"),
            "cathodeMaterials": mats["cathode"],
            "anodeMaterials": mats["anode"],
            "electrolyteMaterials": mats["electrolyte"],
            "hazardousSubstances": g("#34"),
            "dismantlingInfo": g("#36"),
            "partNumbers": g("#37"),
            "sparePartsSource": g("#38"),
            "safetyMeasures": g("#39"),
            "ratedCapacity": num(g("#52")),
            "remainingCapacity": num(g("#53")),
            "certifiedUsableEnergy": num(g("#55")),
            "soce": num(g("#57")),
            "soc": num(g("#58")),
            "minVoltage": num(volts[0]),
            "nominalVoltage": num(volts[1]),
            "maxVoltage": num(volts[2]),
            "originalPower": num(g("#62")),
            "remainingPower": num(g("#63")),
            "moduleInitialResistance": num(r74[0]),
            "moduleResistanceLimit": num(r74[1]),
            **{f"m{i}ResistanceIncrease": num(incs[i]) for i in range(1, 6)},
            "expectedCycles": int(num(g("#77"))),
            "cycles": int(num(g("#78"))),
            "tempAvg": num(temps["avg"]),
            "tempMin": num(temps["min"]),
            "tempMax": num(temps["max"]),
            "deepDischargeEvents": int(num(deep)),
            "overchargeEvents": int(num(over)),
            "accidentInfo": "" if accident.lower().startswith("none") else accident,
            "modelId": model_id,
            "modelName": MODELS.get(model_id, model_id),
            "location": LOCATION.get(bpid, "garage-01"),
            "client": CLIENT.get(bpid, ""),
        })
        inspections += parse_inspection(bpid, str(g("NEW-01") or ""))

        decision = str(g("NEW-04") or "")
        if g("#11") == "Waste":
            outcome = decision.split("–")[0].split("(")[0].strip()
            expected.append({"batteryPassportId": bpid, "outcome": outcome,
                             "justification": decision.split("–", 1)[-1].strip()})

    # Expected demand and score from the system design, "Expected results" table
    oracle = {"BP-0005": ("MD-005", 69), "BP-0006": ("MD-001", 52), "BP-0007": ("", None),
              "BP-0008": ("MD-003", 88), "BP-0009": ("", 25), "BP-0010": ("MD-001", 64),
              "BP-0011": ("MD-004", 35), "BP-0012": ("MD-002", 60)}
    for e in expected:
        e["demand"], e["score"] = oracle[e["batteryPassportId"]]

    ids = [b["batteryPassportId"] for b in batteries]
    if any(not i for i in ids) or len(ids) != len(set(ids)):
        sys.exit("batteryPassportId must be non-empty and unique; import stopped")

    write(DATA / "batteries.csv", batteries)
    write(DATA / "module_inspections.csv", inspections)
    write(DATA / "expected_results.csv", expected)
    export_access_matrix(wb)
    print(f"{len(batteries)} batteries, {len(inspections)} inspections, {len(expected)} expected results")


def export_access_matrix(wb) -> None:
    ws = wb["Access matrix"]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h) for h in rows[0]]
    out = [dict(zip(header, ["" if v is None else str(v) for v in r])) for r in rows[1:] if r[0]]
    write(DATA / "access_matrix.csv", out)


def write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_XLSX)
