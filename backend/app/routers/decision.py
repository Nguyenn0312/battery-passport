"""Challenge 3: module inspection, recommendation, criteria, market demand and the recorded decision."""
from __future__ import annotations

import json
import uuid
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..db import clean, get_graph
from ..events import append_event, canonical, now_iso
from ..notify import notify_org
from ..repo import load_context, load_raw
from ..rules import enforce
from ..security import CurrentUser, require_role
from ..services.decision_engine import DEFAULT_PARAMS, evaluate, urgency
from ..services.facts import battery_facts, load_criteria, load_demands, to_demand, today
from .passports import actor
from .workflow import MeasurementIn, record_measurements

router = APIRouter(tags=["challenge 3"])
sorting_only = require_role("sorting")


# ---- Inspection ---------------------------------------------------------------------
class InspectionIn(BaseModel):
    severity: Literal["None", "Minor", "Severe"]
    defects: list[str] = Field(default_factory=list)
    description: str = Field("", max_length=2000)
    photoUrl: Optional[str] = None
    resistanceIncrease: Optional[float] = Field(None, ge=-50, le=1000)
    measuredOhms: Optional[float] = Field(None, gt=0)


@router.post("/modules/{mid}/inspections")
def inspect_module(mid: str, body: InspectionIn, user: CurrentUser = Depends(sorting_only)):
    rows = get_graph().read(
        """MATCH (b:BatteryInstance)-[:HAS_MODULE]->(m:Module {moduleId: $m})
           RETURN b.batteryPassportId AS b, m.index AS i""", m=mid)
    if not rows:
        raise HTTPException(404, "Module not found")
    bpid, index = rows[0]["b"], rows[0]["i"]
    ctx = load_context(bpid)
    enforce(ctx, user, "inspect")
    insp = clean({"inspectionId": str(uuid.uuid4()), "batteryPassportId": bpid, "moduleId": mid, "moduleIndex": index,
                  "severity": body.severity, "defects": json.dumps(body.defects) if body.defects else None,
                  "description": body.description or ("No visible defect" if body.severity == "None" else None),
                  "photoUrl": body.photoUrl, "inspectedAt": now_iso(), "authorId": user.userId})
    raw = load_raw(bpid)

    def work(tx):
        tx.run("""MATCH (m:Module {moduleId: $m}) MATCH (u:User {userId: $u})
                  CREATE (i:Inspection) SET i = $p CREATE (m)-[:HAS_INSPECTION]->(i) CREATE (i)-[:BY]->(u)""",
               m=mid, u=user.userId, p=insp)
        append_event(tx, "INSPECTION_RECORDED", actor(user), {"moduleId": mid, "severity": body.severity},
                     battery=bpid, subject=("Inspection", insp))
        if body.resistanceIncrease is not None or body.measuredOhms is not None:
            record_measurements(tx, bpid, user, [MeasurementIn(attribute="resistanceIncrease", moduleIndex=index,
                                                               value=body.resistanceIncrease,
                                                               measuredOhms=body.measuredOhms)], raw)
    get_graph().write(work)
    return insp


# ---- Recommendation -----------------------------------------------------------------
def _recommend(bpid: str, profile: Optional[str] = None, exclude: Optional[list[str]] = None) -> dict:
    """profile: None/current = stored weights, 'default' or 'safety-first' = presets (what-if, not stored)."""
    cfg = load_criteria()
    if profile in cfg["profiles"]:
        weights = cfg["profiles"][profile]
    else:
        weights = {c["key"]: c.get("weight", 0) for c in cfg["criteria"]}
    labels = {c["key"]: c["label"] for c in cfg["criteria"]}
    demands = [to_demand(d) for d in load_demands() if d["demandId"] not in (exclude or [])]
    result = evaluate(battery_facts(bpid), demands, weights, labels, cfg["params"], today())
    result["profile"] = profile or "current"
    result["excludedDemands"] = exclude or []
    return result


@router.get("/batteries/{bpid}/recommendation")
def recommendation(bpid: str, profile: Optional[Literal["current", "default", "safety-first"]] = None,
                   exclude: list[str] = Query(default_factory=list), user: CurrentUser = Depends(sorting_only)):
    """Scores of the four options with each criterion's contribution (what-if: ?profile=, ?exclude=MD-004)."""
    ctx = load_context(bpid)
    if not ctx.in_scope(user):
        raise HTTPException(403, "Battery is not in your scope")
    if ctx.status != "Waste":
        raise HTTPException(409, "Only Waste batteries are scored")
    return _recommend(bpid, None if profile == "current" else profile, exclude)


# ---- Decision criteria --------------------------------------------------------------
@router.get("/decision-criteria")
def get_criteria(user: CurrentUser = Depends(sorting_only)):
    return load_criteria()


class CriteriaIn(BaseModel):
    weights: dict[str, float]
    params: dict[str, float] = Field(default_factory=dict)


@router.put("/decision-criteria")
def put_criteria(body: CriteriaIn, user: CurrentUser = Depends(sorting_only)):
    cfg = load_criteria()
    keys = {c["key"] for c in cfg["criteria"]}
    if set(body.weights) != keys:
        raise HTTPException(422, f"Weights must be given for exactly these criteria: {sorted(keys)}")
    if any(w < 0 for w in body.weights.values()):
        raise HTTPException(422, "Weights cannot be negative")
    total = sum(body.weights.values())
    if abs(total - 100) > 0.01:
        raise HTTPException(422, f"Weights must add up to 100% (got {total:g}%)")
    bad = [k for k in body.params if k not in DEFAULT_PARAMS]
    if bad:
        raise HTTPException(422, f"Unknown parameters {bad}")
    if body.params.get("sMin", 30) < 0 or body.params.get("sMin", 30) > 100:
        raise HTTPException(422, "S_min must be between 0 and 100")
    before = {"weights": {c["key"]: c.get("weight") for c in cfg["criteria"]}, "params": cfg["params"]}

    def work(tx):
        for k, w in body.weights.items():
            tx.run("MATCH (c:DecisionCriteria {key: $k}) SET c.weight = $w", k=k, w=float(w))
        if body.params:
            tx.run("MATCH (p:DecisionCriteria {key: '_parameters'}) SET p += $p", p={k: float(v) for k, v in body.params.items()})
        append_event(tx, "CRITERIA_UPDATED", actor(user), {"before": before,
                                                            "after": {"weights": body.weights, "params": body.params}})
    get_graph().write(work)
    return load_criteria()


# ---- Market demand catalogue --------------------------------------------------------
class DemandIn(BaseModel):
    option: Literal["Reuse", "Remanufacture", "Repurpose"]
    useCase: str = Field(min_length=3)
    company: str = Field(min_length=2)
    location: str = ""
    categoriesAccepted: list[Literal["EV", "LMT"]] = Field(min_length=1)
    chemistry: str = "Any"
    minSoce: float = Field(ge=0, le=100)
    capacityKwh: float = Field(gt=0)
    deadline: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.get("/market-demand")
def get_demand(user: CurrentUser = Depends(sorting_only)):
    t = today()
    return [{**d, "urgency": urgency(d["deadline"], t)} for d in load_demands(include_closed=True)]


@router.post("/market-demand")
def add_demand(body: DemandIn, user: CurrentUser = Depends(sorting_only)):
    existing = [d["demandId"] for d in load_demands(include_closed=True)]
    n = max([int(x.split("-")[1]) for x in existing if x.split("-")[-1].isdigit()] or [0]) + 1
    d = {"demandId": f"MD-{n:03d}", **body.model_dump(), "open": True, "createdAt": now_iso(), "createdBy": user.userId}

    def work(tx):
        tx.run("CREATE (d:MarketDemand) SET d = $p", p=d)
        append_event(tx, "MARKET_DEMAND_ADDED", actor(user), {"demandId": d["demandId"], "demand": d})
    get_graph().write(work)
    return d


class DemandPatch(BaseModel):
    open: bool


@router.patch("/market-demand/{did}")
def toggle_demand(did: str, body: DemandPatch, user: CurrentUser = Depends(sorting_only)):
    if not get_graph().read("MATCH (d:MarketDemand {demandId: $d}) RETURN d.demandId AS id", d=did):
        raise HTTPException(404, "Demand not found")

    def work(tx):
        tx.run("MATCH (d:MarketDemand {demandId: $d}) SET d.open = $o", d=did, o=body.open)
        append_event(tx, "MARKET_DEMAND_OPENED" if body.open else "MARKET_DEMAND_CLOSED", actor(user), {"demandId": did})
    get_graph().write(work)
    return {"demandId": did, "open": body.open}


# ---- Decision -------------------------------------------------------------------------
class DecisionIn(BaseModel):
    option: Literal["Reuse", "Remanufacture", "Repurpose", "Recycle"]
    demandId: Optional[str] = None
    justification: str = Field("", max_length=4000)


@router.post("/batteries/{bpid}/decision")
def record_decision(bpid: str, body: DecisionIn, user: CurrentUser = Depends(sorting_only)):
    ctx = load_context(bpid)
    enforce(ctx, user, "decide")
    rec = _recommend(bpid)
    option_info = rec["options"].get(body.option, {})
    if body.option != "Recycle" and not option_info.get("eligible"):
        raise HTTPException(422, f"{body.option} is not possible for this battery: {option_info.get('why') or rec['reason']}")
    demand_id = body.demandId
    if body.option != "Recycle":
        allowed = [d["demandId"] for d in option_info["demands"]]
        demand_id = demand_id or (rec["demand"] or {}).get("demandId") if body.option == rec["recommendation"] else demand_id
        demand_id = demand_id or (allowed[0] if allowed else None)
        if demand_id not in allowed:
            raise HTTPException(422, f"Demand {demand_id} does not match {body.option}; possible: {allowed}")
    else:
        demand_id = None
    accepted = body.option == rec["recommendation"] and demand_id == (rec["demand"] or {}).get("demandId")
    if not accepted and len(body.justification.strip()) < 5:
        raise HTTPException(422, "Overriding the recommendation needs a written reason")
    justification = body.justification.strip() or f"Recommendation accepted: {rec['reason'] or body.option}"
    dec = clean({
        "decisionId": f"DEC-{uuid.uuid4().hex[:8].upper()}", "batteryPassportId": bpid, "option": body.option,
        "recommended": rec["recommendation"], "accepted": accepted, "score": rec["score"], "demandId": demand_id,
        "stoppedAt": rec["stoppedAt"], "reason": rec["reason"], "justification": justification,
        "contributions": canonical(rec["contributions"]), "checks": canonical(rec["checks"]),
        "weights": canonical(rec["weights"]), "params": canonical(rec["params"]),
        "decidedAt": now_iso(), "authorId": user.userId, "authorName": user.displayName, "centre": user.orgName,
    })

    def work(tx):
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (u:User {userId: $u})
                  CREATE (d:RecyclingDecision) SET d = $p CREATE (d)-[:FOR]->(b) CREATE (d)-[:BY]->(u)""",
               b=bpid, u=user.userId, p=dec)
        tx.run("""MATCH (d:RecyclingDecision {decisionId: $d}) MATCH (c:DecisionCriteria)
                  CREATE (d)-[:USED]->(c)""", d=dec["decisionId"])
        if demand_id:
            tx.run("""MATCH (d:RecyclingDecision {decisionId: $d}) MATCH (m:MarketDemand {demandId: $m})
                      CREATE (d)-[:MATCHES]->(m)""", d=dec["decisionId"], m=demand_id)
        append_event(tx, "DECISION_RECORDED", actor(user), {"decisionId": dec["decisionId"], "option": body.option,
                                                             "demandId": demand_id, "score": rec["score"],
                                                             "accepted": accepted}, battery=bpid,
                     subject=("RecyclingDecision", dec))
        notify_org(tx, ctx.owner_org_id, "DECISION", f"Decision for {bpid}: {body.option}",
                   f"{user.orgName}: {justification}", bpid, f"/p/{bpid}")
    get_graph().write(work)
    return {**dec, "contributions": rec["contributions"], "checks": rec["checks"]}


@router.get("/decisions")
def decisions(user: CurrentUser = Depends(require_role("owner", "sorting"))):
    if user.role == "owner":
        q = """MATCH (:Organization {orgId: $o})-[:REPRESENTS]->(:EconomicOperator)-[:BUILD]->(b:BatteryInstance)
               MATCH (d:RecyclingDecision)-[:FOR]->(b) RETURN properties(d) AS d"""
    else:
        q = """MATCH (d:RecyclingDecision)-[:BY]->(:User)-[:WORKS_FOR]->(:Organization {orgId: $o})
               RETURN properties(d) AS d"""
    out = []
    for r in get_graph().read(q, o=user.orgId):
        d = r["d"]
        for k in ("contributions", "checks", "weights", "params"):
            if isinstance(d.get(k), str):
                d[k] = json.loads(d[k])
        out.append(d)
    return sorted(out, key=lambda d: d.get("decidedAt", ""), reverse=True)
