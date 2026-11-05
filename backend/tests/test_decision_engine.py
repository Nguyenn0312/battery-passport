"""Acceptance scenario 8 and 10 on the pure engine: the 8 Waste batteries of the dataset."""
from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from app.services.decision_engine import BatteryFacts, Demand, ModuleFacts, evaluate

DATA = Path(__file__).resolve().parents[2] / "data"
TODAY = date(2026, 11, 5)


def _csv(name):
    with (DATA / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _f(v):
    return None if v in ("", None) else float(v)


BATTERIES = {r["batteryPassportId"]: r for r in _csv("batteries.csv")}
INSPECTIONS = _csv("module_inspections.csv")
EXPECTED = _csv("expected_results.csv")
CRITERIA = _csv("decision_criteria.csv")
DEMANDS = [Demand(d["demandId"], d["option"], d["useCase"], d["company"], d["location"],
                  d["categoriesAccepted"].split(";"), d["chemistry"], float(d["minSoce"]),
                  float(d["capacityKwh"]), d["deadline"]) for d in _csv("market_demand.csv")]
WEIGHTS = {c["key"]: float(c["weight"]) for c in CRITERIA}
SAFETY_FIRST = {c["key"]: float(c["safetyFirstWeight"]) for c in CRITERIA}


def facts(bpid: str, drop: tuple[str, ...] = ()) -> BatteryFacts:
    b = BATTERIES[bpid]
    insp = {int(i["moduleIndex"]): i for i in INSPECTIONS if i["batteryPassportId"] == bpid}
    mods = [ModuleFacts(i, _f(b["moduleInitialResistance"]), _f(b[f"m{i}ResistanceIncrease"]),
                        _f(b["moduleResistanceLimit"]), insp.get(i, {}).get("severity"),
                        insp.get(i, {}).get("description")) for i in range(1, 6)]
    f = BatteryFacts(
        battery_passport_id=bpid, category=b["category"], chemistry=b["chemistry"], soce=_f(b["soce"]),
        expected_cycles=_f(b["expectedCycles"]), cycles=_f(b["cycles"]),
        put_into_service=b["putIntoServiceDate"] or None, manufacturing_date=b["manufacturingDate"],
        deep_discharge_events=_f(b["deepDischargeEvents"]), overcharge_events=_f(b["overchargeEvents"]),
        temp_max=_f(b["tempMax"]), accident_reported=bool(b["accidentInfo"]),
        carbon_footprint=_f(b["carbonFootprint"]), certified_usable_energy=_f(b["certifiedUsableEnergy"]),
        dismantling_info=b["dismantlingInfo"], part_numbers=b["partNumbers"],
        spare_parts_source=b["sparePartsSource"], modules=mods, inspected=bool(insp))
    for attr in drop:
        setattr(f, attr, None)
    return f


@pytest.mark.parametrize("row", EXPECTED, ids=[r["batteryPassportId"] for r in EXPECTED])
def test_expected_results(row):
    r = evaluate(facts(row["batteryPassportId"]), DEMANDS, WEIGHTS, today=TODAY)
    assert r["recommendation"] == row["outcome"]
    assert (r["demand"] or {}).get("demandId", "") == row["demand"]
    if row["score"]:
        assert abs(r["score"] - float(row["score"])) <= 1, r["score"]
    else:
        assert r["score"] is None  # safety gate, not scored


def test_bp0011_safety_first_profile_turns_recycle():
    r = evaluate(facts("BP-0011"), DEMANDS, SAFETY_FIRST, today=TODAY)
    assert abs(r["score"] - 25) <= 1
    assert r["recommendation"] == "Recycle"


def test_bp0011_without_md004_turns_recycle():
    r = evaluate(facts("BP-0011"), [d for d in DEMANDS if d.demand_id != "MD-004"], WEIGHTS, today=TODAY)
    assert r["recommendation"] == "Recycle" and r["stoppedAt"] == "Eligibility"


def test_missing_voluntary_inputs_rescale():
    r = evaluate(facts("BP-0006", drop=("deep_discharge_events", "overcharge_events")), DEMANDS, WEIGHTS, today=TODAY)
    assert r["recommendation"] == "Repurpose"
    used = [c for c in r["contributions"] if not c["dropped"]]
    assert abs(sum(c["effectiveWeight"] for c in used) - 100) < 0.1
