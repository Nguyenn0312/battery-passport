"""Gather the decision-engine inputs from the graph (dump + latest measurements + inspections)."""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

from ..config import settings
from ..db import get_graph
from ..repo import current, latest, load_raw, measurements, modules
from .decision_engine import DEFAULT_PARAMS, BatteryFacts, Demand, ModuleFacts

PROFILE_KEYS = {"default": "weight", "safety-first": "safetyFirstWeight"}


def today() -> date:
    if settings.reference_date:
        return date.fromisoformat(settings.reference_date)
    return date.today()


def _num(v) -> Optional[float]:
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def battery_facts(bpid: str) -> BatteryFacts:
    raw = load_raw(bpid)
    ms = measurements(bpid)

    def cur(key: str, node: str, prop: str):
        m = latest(ms, key)
        return m.get("value") if m else raw.get(node, {}).get(prop)

    c = lambda key: current(raw, key)  # noqa: E731  owner revision first, then the dump
    mods = []
    for m in modules(bpid):
        last_inc = latest(ms, "resistanceIncrease", m["index"])
        insp = (m.get("inspections") or [None])[-1]
        mods.append(ModuleFacts(index=m["index"], initial_resistance=_num(c("moduleInitialResistance")),
                                resistance_increase=_num(last_inc.get("value")) if last_inc else None,
                                limit=_num(c("moduleResistanceLimit")),
                                severity=(insp or {}).get("severity"), description=(insp or {}).get("description")))
    accident_rows = get_graph().read(
        "MATCH (a:AccidentReport)-[:FOR]->(:BatteryInstance {batteryPassportId: $b}) RETURN count(a) AS n", b=bpid)
    accident_info = cur("accidentInfo", "dd", "accidents")
    accident = bool(accident_info and str(accident_info).lower() not in ("none", "none reported")) or accident_rows[0]["n"] > 0
    category = "LMT" if "light" in str(c("category") or "").lower() else "EV"
    return BatteryFacts(
        battery_passport_id=bpid, category=category, chemistry=c("chemistry"),
        soce=_num(cur("soce", "dp", "soce")),
        expected_cycles=_num(c("expectedCycles")), cycles=_num(cur("cycles", "dd", "cycles")),
        put_into_service=c("putIntoServiceDate"), manufacturing_date=c("manufacturingDate"),
        deep_discharge_events=_num(cur("deepDischargeEvents", "dd", "deepDischargeEvents")),
        overcharge_events=_num(cur("overchargeEvents", "dd", "overchargeEvents")),
        temp_max=_num(cur("tempMax", "dd", "tempMax")), accident_reported=accident,
        carbon_footprint=_num(c("carbonFootprint")),
        certified_usable_energy=_num(c("certifiedUsableEnergy")),
        dismantling_info=c("dismantlingInfo"), part_numbers=c("partNumbers"), spare_parts_source=c("sparePartsSource"),
        modules=mods, inspected=any(m.severity for m in mods))


def load_criteria() -> dict[str, Any]:
    g = get_graph()
    crit = [r["c"] for r in g.read("MATCH (c:DecisionCriteria) WHERE c.key <> '_parameters' RETURN properties(c) AS c")]
    crit.sort(key=lambda c: c.get("position", 0))
    params_rows = g.read("MATCH (p:DecisionCriteria {key: '_parameters'}) RETURN properties(p) AS p")
    params = {**DEFAULT_PARAMS}
    if params_rows:
        params.update({k: v for k, v in params_rows[0]["p"].items() if k in DEFAULT_PARAMS})
    return {"criteria": crit, "params": params,
            "profiles": {name: {c["key"]: c.get(prop, 0) for c in crit} for name, prop in PROFILE_KEYS.items()}}


def load_demands(include_closed: bool = False) -> list[dict[str, Any]]:
    rows = [r["d"] for r in get_graph().read("MATCH (d:MarketDemand) RETURN properties(d) AS d")]
    rows.sort(key=lambda d: d["demandId"])
    return [d for d in rows if include_closed or d.get("open", True)]


def to_demand(d: dict) -> Demand:
    return Demand(d["demandId"], d["option"], d.get("useCase", ""), d.get("company", ""), d.get("location", ""),
                  list(d.get("categoriesAccepted") or []), d.get("chemistry", "Any"), float(d.get("minSoce", 0)),
                  float(d.get("capacityKwh", 0)), d["deadline"], bool(d.get("open", True)))
