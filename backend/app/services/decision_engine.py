"""Challenge 3 decision engine: what should the sorting centre do with this battery, and why?

Pure functions, no database access: the API gathers the facts from the graph, this
module scores them. Every rule and bound comes from `DecisionCriteria` data, never code.

Algorithm (system design, "Challenge 3, decision engine"):
  1. inspect each module (Inspection nodes, done before calling the engine)
  2. safety gate      any Severe defect                         -> Recycle ("safety rule")
  3. module check     initial (#74) x (1 + increase #75) > limit -> faulty module
  4. eligibility      an open MarketDemand must match            -> else Recycle ("no matching demand")
  5. score            S = 10 * sum(w_i s_i) / sum(w_i), 0..100, missing inputs dropped and rescaled
  6. threshold        S < S_min                                   -> Recycle ("score below threshold")
  7. choose           Reuse, then Remanufacture, then Repurpose; most urgent matching demand
  8. record           done by the API (RecyclingDecision)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

OPTIONS_PRIORITY = ["Reuse", "Remanufacture", "Repurpose"]
ALL_OPTIONS = OPTIONS_PRIORITY + ["Recycle"]

DEFAULT_PARAMS: dict[str, float] = {
    "sMin": 30,
    "maxFaultyRemanufacture": 2,
    "tempLimit": 45,
    "soceLow": 50,
    "soceHigh": 95,
    "ratioGood": 0.5,
    "ratioBad": 1.0,
    "ageMaxYears": 12,
    "eventPenalty": 1.5,
    "tempPenalty": 2,
    "carbonMax": 4000,
}

RAW_MATERIAL_SCORE = {"LFP": 10, "NMC622": 5, "NMC811": 3}


@dataclass
class ModuleFacts:
    index: int
    initial_resistance: Optional[float]
    resistance_increase: Optional[float]  # percent, e.g. 160 for +160 %
    limit: Optional[float]
    severity: Optional[str] = None  # None | Minor | Severe (latest inspection)
    description: Optional[str] = None

    @property
    def current_resistance(self) -> Optional[float]:
        if self.initial_resistance is None or self.resistance_increase is None:
            return None
        return self.initial_resistance * (1 + self.resistance_increase / 100)

    @property
    def ratio(self) -> Optional[float]:
        cur = self.current_resistance
        if cur is None or not self.limit:
            return None
        return cur / self.limit

    @property
    def faulty(self) -> bool:
        r = self.ratio
        return r is not None and r > 1.0


@dataclass
class BatteryFacts:
    battery_passport_id: str
    category: Optional[str]  # EV | LMT
    chemistry: Optional[str]
    soce: Optional[float]
    expected_cycles: Optional[float] = None
    cycles: Optional[float] = None
    put_into_service: Optional[str] = None  # YYYY-MM or YYYY-MM-DD
    manufacturing_date: Optional[str] = None
    deep_discharge_events: Optional[float] = None
    overcharge_events: Optional[float] = None
    temp_max: Optional[float] = None
    accident_reported: bool = False
    carbon_footprint: Optional[float] = None  # kg CO2e / kWh  (#19)
    certified_usable_energy: Optional[float] = None  # kWh (#55)
    dismantling_info: Optional[str] = None  # #36
    part_numbers: Optional[str] = None  # #37
    spare_parts_source: Optional[str] = None  # #38
    modules: list[ModuleFacts] = field(default_factory=list)
    inspected: bool = False


@dataclass
class Demand:
    demand_id: str
    option: str
    use_case: str
    company: str
    location: str
    categories: list[str]
    chemistry: str  # "Any" or a prefix such as "NMC"
    min_soce: float
    capacity_kwh: float
    deadline: str  # YYYY-MM-DD
    open: bool = True


def _clamp(x: float, lo: float = 0.0, hi: float = 10.0) -> float:
    return max(lo, min(hi, x))


def _parse_date(text: Optional[str]) -> Optional[date]:
    if not text:
        return None
    parts = [int(p) for p in str(text)[:10].split("-")]
    while len(parts) < 3:
        parts.append(1)
    return date(parts[0], parts[1], parts[2])


def urgency(deadline: str, today: date) -> str:
    days = (_parse_date(deadline) - today).days
    if days <= 90:
        return "High"
    if days <= 180:
        return "Medium"
    return "Low"


def _chemistry_matches(required: str, chemistry: Optional[str]) -> bool:
    if not required or required.lower() == "any":
        return True
    return bool(chemistry) and chemistry.upper().startswith(required.upper())


def evaluate(
    facts: BatteryFacts,
    demands: list[Demand],
    weights: dict[str, float],
    labels: Optional[dict[str, str]] = None,
    params: Optional[dict[str, float]] = None,
    today: Optional[date] = None,
) -> dict[str, Any]:
    p = {**DEFAULT_PARAMS, **(params or {})}
    today = today or date.today()
    labels = labels or {}
    checks: list[dict[str, Any]] = []

    modules = sorted(facts.modules, key=lambda m: m.index)
    module_view = [
        {
            "index": m.index,
            "currentResistance": _round(m.current_resistance, 5),
            "limit": m.limit,
            "ratio": _round(m.ratio, 3),
            "faulty": m.faulty,
            "severity": m.severity or "None",
            "description": m.description,
        }
        for m in modules
    ]
    faulty = [m.index for m in modules if m.faulty]
    severe = [m.index for m in modules if (m.severity or "").lower() == "severe"]

    result: dict[str, Any] = {
        "batteryPassportId": facts.battery_passport_id,
        "modules": module_view,
        "faultyModules": faulty,
        "checks": checks,
        "options": {},
        "score": None,
        "contributions": [],
        "recommendation": "Recycle",
        "demand": None,
        "stoppedAt": None,
        "reason": None,
        "params": p,
        "weights": weights,
        "computedAt": today.isoformat(),
    }

    # 2. Safety gate ------------------------------------------------------------------
    if severe:
        checks.append({"name": "Safety gate", "passed": False,
                       "detail": f"Severe defect on module(s) {', '.join(map(str, severe))}"})
        result.update(stoppedAt="Safety gate", reason="safety rule")
        result["options"] = {o: {"eligible": o == "Recycle", "demands": [],
                                 "why": "safety rule" if o != "Recycle" else "fallback"} for o in ALL_OPTIONS}
        return result
    checks.append({"name": "Safety gate", "passed": True,
                   "detail": "No severe defect" if facts.inspected else "No inspection recorded yet"})

    # 3. Module check -----------------------------------------------------------------
    checks.append({"name": "Module check", "passed": len(faulty) == 0,
                   "detail": (f"{len(faulty)} faulty module(s): {', '.join(map(str, faulty))}"
                              if faulty else "All modules within the manufacturer limit")})

    # 4. Eligibility --------------------------------------------------------------------
    reman_ready = bool(facts.dismantling_info) and bool(facts.part_numbers) and bool(facts.spare_parts_source)
    options: dict[str, dict[str, Any]] = {}
    for option in OPTIONS_PRIORITY:
        matching, why = [], []
        if option in ("Reuse", "Repurpose") and faulty:
            why.append("needs 0 faulty modules")
        if option == "Remanufacture":
            if not (1 <= len(faulty) <= p["maxFaultyRemanufacture"]):
                why.append(f"needs 1 to {int(p['maxFaultyRemanufacture'])} faulty modules")
            if not reman_ready:
                why.append("needs dismantling information (#36) and spare parts (#37, #38)")
        for d in demands:
            if d.option != option or not d.open:
                continue
            reasons = []
            if facts.category not in d.categories:
                reasons.append("category")
            if not _chemistry_matches(d.chemistry, facts.chemistry):
                reasons.append("chemistry")
            if facts.soce is None or facts.soce < d.min_soce:
                reasons.append(f"SOCE below {d.min_soce:g}%")
            if _parse_date(d.deadline) < today:
                reasons.append("deadline passed")
            if not reasons:
                matching.append(d)
        if not why and matching:
            matching.sort(key=lambda d: d.deadline)
            options[option] = {"eligible": True, "why": "matching demand",
                               "demands": [_demand_view(d, today) for d in matching]}
        else:
            if not matching:
                why.append("no matching demand")
            options[option] = {"eligible": False, "why": "; ".join(why), "demands": []}
    options["Recycle"] = {"eligible": True, "why": "always possible (material recovery)", "demands": []}
    result["options"] = options
    eligible = [o for o in OPTIONS_PRIORITY if options[o]["eligible"]]

    # 5. Score (always computed for transparency once the safety gate is passed) --------
    excluded = faulty if 1 <= len(faulty) <= p["maxFaultyRemanufacture"] else []
    contributions = _score(facts, modules, excluded, weights, labels, p, today)
    total_w = sum(c["weight"] for c in contributions if c["score"] is not None)
    s = None
    if total_w > 0:
        s = 10 * sum(c["weight"] * c["score"] for c in contributions if c["score"] is not None) / total_w
        for c in contributions:
            if c["score"] is not None:
                c["effectiveWeight"] = round(100 * c["weight"] / total_w, 2)
                c["contribution"] = round(10 * c["weight"] * c["score"] / total_w, 2)
    result["score"] = _round(s, 1)
    result["contributions"] = contributions

    if not eligible:
        checks.append({"name": "Eligible demand", "passed": False, "detail": "No open demand matches"})
        result.update(stoppedAt="Eligibility", reason="no matching demand")
        return result
    checks.append({"name": "Eligible demand", "passed": True, "detail": ", ".join(eligible)})

    # 6. Threshold ----------------------------------------------------------------------
    if s is None or s < p["sMin"]:
        checks.append({"name": "Threshold", "passed": False,
                       "detail": f"S = {_round(s, 1)} below S_min {p['sMin']:g}"})
        result.update(stoppedAt="Threshold", reason="score below threshold")
        return result
    checks.append({"name": "Threshold", "passed": True, "detail": f"S = {s:.1f} ≥ {p['sMin']:g}"})

    # 7. Choose ------------------------------------------------------------------------
    choice = eligible[0]
    demand = options[choice]["demands"][0]
    result.update(stoppedAt="Choose", recommendation=choice, demand=demand,
                  reason=f"{choice} via {demand['demandId']} ({demand['useCase']})")
    return result


def _demand_view(d: Demand, today: date) -> dict[str, Any]:
    return {"demandId": d.demand_id, "option": d.option, "useCase": d.use_case, "company": d.company,
            "location": d.location, "minSoce": d.min_soce, "deadline": d.deadline,
            "capacityKwh": d.capacity_kwh, "urgency": urgency(d.deadline, today)}


def _score(facts: BatteryFacts, modules: list[ModuleFacts], excluded: list[int], weights: dict[str, float],
           labels: dict[str, str], p: dict[str, float], today: date) -> list[dict[str, Any]]:
    out = []

    def add(key: str, score: Optional[float], value: str):
        out.append({"key": key, "label": labels.get(key, key), "weight": float(weights.get(key, 0)),
                    "score": None if score is None else round(score, 2), "input": value,
                    "effectiveWeight": 0.0, "contribution": 0.0,
                    "dropped": score is None})

    # State of health
    if facts.soce is None:
        add("soce", None, "missing #57")
    else:
        add("soce", _clamp(10 * (facts.soce - p["soceLow"]) / (p["soceHigh"] - p["soceLow"])),
            f"SOCE {facts.soce:g}%")

    # Module resistance, worst module kept in the pack
    kept = [m for m in modules if m.index not in excluded and m.ratio is not None]
    if not kept:
        add("resistance", None, "missing #74/#75")
    else:
        worst = max(kept, key=lambda m: m.ratio)
        r = worst.ratio
        sc = 10 if r <= p["ratioGood"] else 0 if r >= p["ratioBad"] else 10 * (p["ratioBad"] - r) / (p["ratioBad"] - p["ratioGood"])
        note = f"worst kept M{worst.index} at {r * 100:.0f}% of limit"
        if excluded:
            note += f" (M{', M'.join(map(str, excluded))} replaced)"
        add("resistance", sc, note)

    # Remaining cycles
    if not facts.expected_cycles or facts.cycles is None:
        add("cycles", None, "missing #77/#78")
    else:
        share = max(0.0, (facts.expected_cycles - facts.cycles) / facts.expected_cycles)
        add("cycles", _clamp(10 * share), f"{facts.cycles:g} of {facts.expected_cycles:g} cycles used")

    # Age
    start = _parse_date(facts.put_into_service) or _parse_date(facts.manufacturing_date)
    if not start:
        add("age", None, "missing #7/#6")
    else:
        years = (today - start).days / 365.25
        src = "#7" if facts.put_into_service else "#6"
        add("age", _clamp(10 * (1 - years / p["ageMaxYears"])), f"{years:.1f} years ({src})")

    # Negative events
    if facts.deep_discharge_events is None or facts.overcharge_events is None:
        add("negativeEvents", None, "missing #91/#92")
    else:
        n = facts.deep_discharge_events + facts.overcharge_events
        sc = 10 - p["eventPenalty"] * n
        hot = facts.temp_max is not None and facts.temp_max > p["tempLimit"]
        if hot:
            sc -= p["tempPenalty"]
        txt = f"{n:g} event(s)" + (f", max {facts.temp_max:g} °C" if facts.temp_max is not None else "")
        add("negativeEvents", max(0.0, sc), txt)

    # Accident or visual damage (severe defects already stopped at the safety gate)
    minor = [m.index for m in modules if (m.severity or "").lower() == "minor"]
    if facts.accident_reported:
        add("damage", 4, "accident reported (#93)")
    elif minor:
        add("damage", 7, f"minor defects on M{', M'.join(map(str, minor))}")
    else:
        add("damage", 10, "no accident, no visible defect")

    # Carbon footprint avoided
    if facts.carbon_footprint is None or facts.certified_usable_energy is None:
        add("carbon", None, "missing #19/#55")
    else:
        kg = facts.carbon_footprint * facts.certified_usable_energy
        add("carbon", _clamp(10 * kg / p["carbonMax"]), f"{kg:,.0f} kg CO2e")

    # Critical raw material value
    chem = (facts.chemistry or "").upper()
    if not chem:
        add("rawMaterial", None, "missing #31")
    else:
        add("rawMaterial", RAW_MATERIAL_SCORE.get(chem, 5), chem)

    return out


def _round(x: Optional[float], n: int) -> Optional[float]:
    return None if x is None else round(x, n)
