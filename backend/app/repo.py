"""Read side: load one battery from the dump + extension as plain dicts."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Optional

from fastapi import HTTPException

from .db import get_graph


@dataclass
class BatteryContext:
    bpid: str
    status: str
    model_name: Optional[str]
    owner_org_id: Optional[str]
    location_org_id: Optional[str]
    location_org_type: Optional[str]
    location_name: Optional[str]
    client_ids: list[str] = field(default_factory=list)
    open_request: Optional[dict] = None
    last_request: Optional[dict] = None
    approved_request: Optional[dict] = None
    transfer: Optional[dict] = None  # latest transfer order with fromOrgId / toOrgId
    removed: bool = False
    garage_measurements: int = 0
    inspected_modules: set[int] = field(default_factory=set)
    decision: Optional[dict] = None
    qr_url: Optional[str] = None
    qr_issued_at: Optional[str] = None
    accident_reports: int = 0

    @property
    def stage(self) -> str:
        if self.status != "Waste":
            if self.open_request:
                return "AWAITING_CLIENT" if self.open_request.get("state") == "AWAITING_CLIENT" else "AWAITING_OWNER"
            return "IN_SERVICE"
        if self.decision:
            return "DECIDED"
        if self.location_org_type == "SORTING_CENTRE":
            return "AT_CENTRE"
        if self.transfer and self.transfer.get("state") == "IN_TRANSFER":
            return "IN_TRANSFER"
        if self.removed:
            return "REMOVED"
        return "WASTE"

    def in_scope(self, user) -> bool:
        if user is None:
            return False
        if user.role == "owner":
            return bool(user.orgId) and user.orgId == self.owner_org_id
        if user.role == "garage":
            return bool(user.orgId) and user.orgId == self.location_org_id
        if user.role == "sorting":
            incoming = (self.transfer or {}).get("state") == "IN_TRANSFER" and (self.transfer or {}).get("toOrgId") == user.orgId
            return bool(user.orgId) and (user.orgId == self.location_org_id or incoming)
        if user.role == "client":
            return user.userId in self.client_ids
        return False


STAGE_LABEL = {
    "IN_SERVICE": "In service", "AWAITING_CLIENT": "Awaiting client consent", "AWAITING_OWNER": "Awaiting owner approval", "WASTE": "Waste, awaiting removal",
    "REMOVED": "Removed, awaiting transfer", "IN_TRANSFER": "In transfer", "AT_CENTRE": "At sorting centre",
    "DECIDED": "Decision recorded",
}


def exists(bpid: str) -> bool:
    return bool(get_graph().read("MATCH (b:BatteryInstance {batteryPassportId: $b}) RETURN b.batteryPassportId AS id", b=bpid))


def load_context(bpid: str) -> BatteryContext:
    g = get_graph()
    rows = g.read(
        """
        MATCH (b:BatteryInstance {batteryPassportId: $b})
        OPTIONAL MATCH (m:Model)-[:HAS_BATTERY_INSTANCE]->(b)
        OPTIONAL MATCH (eo:EconomicOperator)-[:BUILD]->(b)
        OPTIONAL MATCH (own:Organization)-[:REPRESENTS]->(eo)
        OPTIONAL MATCH (b)-[:LOCATED_AT]->(loc:Organization)
        RETURN properties(b) AS b, m.name AS model, own.orgId AS ownerOrg,
               loc.orgId AS locId, loc.type AS locType, loc.name AS locName
        """, b=bpid)
    if not rows:
        raise HTTPException(404, "Passport not found")
    r = rows[0]
    b = r["b"]
    ctx = BatteryContext(bpid=bpid, status=b.get("status"), model_name=r["model"], owner_org_id=r["ownerOrg"],
                         location_org_id=r["locId"], location_org_type=r["locType"], location_name=r["locName"],
                         qr_url=b.get("qrUrl"), qr_issued_at=b.get("qrIssuedAt"))
    ctx.client_ids = [x["id"] for x in g.read(
        "MATCH (u:User)-[:OWNS]->(:BatteryInstance {batteryPassportId: $b}) RETURN u.userId AS id", b=bpid)]
    reqs = [x["r"] for x in g.read(
        "MATCH (r:StatusChangeRequest)-[:FOR]->(:BatteryInstance {batteryPassportId: $b}) RETURN properties(r) AS r", b=bpid)]
    reqs.sort(key=lambda x: x.get("createdAt", ""))
    ctx.last_request = reqs[-1] if reqs else None
    # a request is pending while the client (NEW-05) or the owner still has to answer
    ctx.open_request = next((x for x in reqs if x.get("state") in ("AWAITING_CLIENT", "OPEN")), None)
    ctx.approved_request = next((x for x in reversed(reqs) if x.get("state") == "APPROVED"), None)
    trs = g.read(
        """
        MATCH (t:TransferOrder)-[:FOR]->(:BatteryInstance {batteryPassportId: $b})
        OPTIONAL MATCH (t)-[:FROM]->(f:Organization)
        OPTIONAL MATCH (t)-[:TO]->(to:Organization)
        RETURN properties(t) AS t, f.orgId AS fromId, f.name AS fromName, to.orgId AS toId, to.name AS toName
        """, b=bpid)
    trs.sort(key=lambda x: x["t"].get("createdAt", ""))
    if trs:
        last = trs[-1]
        ctx.transfer = {**last["t"], "fromOrgId": last["fromId"], "fromOrgName": last["fromName"],
                        "toOrgId": last["toId"], "toOrgName": last["toName"]}
    ctx.removed = bool(g.read(
        "MATCH (e:Event {chainId: $b, type: 'BATTERY_REMOVED'}) RETURN count(e) AS n", b=bpid)[0]["n"])
    ctx.garage_measurements = g.read(
        "MATCH (m:Measurement {batteryPassportId: $b, source: 'GARAGE'}) RETURN count(m) AS n", b=bpid)[0]["n"]
    ctx.inspected_modules = {x["i"] for x in g.read(
        """MATCH (:BatteryInstance {batteryPassportId: $b})-[:HAS_MODULE]->(m:Module)-[:HAS_INSPECTION]->(:Inspection)
           RETURN DISTINCT m.index AS i""", b=bpid)}
    dec = g.read("MATCH (d:RecyclingDecision)-[:FOR]->(:BatteryInstance {batteryPassportId: $b}) RETURN properties(d) AS d",
                 b=bpid)
    ctx.decision = dec[0]["d"] if dec else None
    ctx.accident_reports = g.read(
        "MATCH (a:AccidentReport)-[:FOR]->(:BatteryInstance {batteryPassportId: $b}) RETURN count(a) AS n", b=bpid)[0]["n"]
    return ctx


def _materials(node: dict | None, key: str) -> Optional[str]:
    if not node:
        return None
    names = node.get(f"{key}MaterialsList") or []
    pct = node.get("percentageList") or []
    return ", ".join(f"{n} {p:g}%" if isinstance(p, (int, float)) else n for n, p in zip(names, pct)) or None


def load_raw(bpid: str) -> dict[str, dict]:
    g = get_graph()
    rows = g.read(
        """
        MATCH (b:BatteryInstance {batteryPassportId: $b})
        OPTIONAL MATCH (m:Model)-[:HAS_BATTERY_INSTANCE]->(b)
        OPTIONAL MATCH (t:Type)-[:HAS_MODEL]->(m)
        OPTIONAL MATCH (c:Company)-[:HAS_TYPE]->(t)
        OPTIONAL MATCH (eo:EconomicOperator)-[:BUILD]->(b)
        OPTIONAL MATCH (m)-[:HAS_COMPOSITION]->(comp:Composition)
        OPTIONAL MATCH (comp)-[:HAS_ANODE]->(an:Anode)
        OPTIONAL MATCH (comp)-[:HAS_CATHODE]->(ca:Cathode)
        OPTIONAL MATCH (comp)-[:HAS_ELECTROLYTE]->(el:Electrolyte)
        OPTIONAL MATCH (m)-[:HAS_STATIC_PERFORMANCE]->(sp:StaticPerformance)
        OPTIONAL MATCH (m)-[:HAS_STATIC_DURABILITY]->(sd:StaticDurability)
        OPTIONAL MATCH (m)-[:HAS_CIRCULARITY]->(circ:Circularity)
        OPTIONAL MATCH (m)-[:HAS_CARBON_FOOTPRINT]->(cf:CarbonFootprint)
        OPTIONAL MATCH (b)-[:HAS_DYNAMIC_PERFORMANCE]->(dp:DynamicPerformance)
        OPTIONAL MATCH (b)-[:HAS_DYNAMIC_DURABILITY]->(dd:DynamicDurability)
        RETURN properties(b) AS b, properties(m) AS model, properties(t) AS type, properties(c) AS company,
               properties(eo) AS eo, properties(comp) AS comp, properties(an) AS anode, properties(ca) AS cathode,
               properties(el) AS electrolyte, properties(sp) AS sp, properties(sd) AS sd, properties(circ) AS circ,
               properties(cf) AS cf, properties(dp) AS dp, properties(dd) AS dd
        """, b=bpid)
    if not rows:
        raise HTTPException(404, "Passport not found")
    raw = {k: (v or {}) for k, v in rows[0].items()}
    for part in ("anode", "cathode", "electrolyte"):
        raw[part] = {**raw[part], "materials": _materials(raw[part], part)}
    # Owner revisions of static data (extension; the dump is never modified)
    revs = g.read("MATCH (r:StaticRevision {batteryPassportId: $b}) RETURN properties(r) AS r", b=bpid)
    raw["revisions"] = {}
    for r in sorted((x["r"] for x in revs), key=lambda x: x.get("revisedAt", "")):
        raw["revisions"][r["field"]] = r
    return raw


def current(raw: dict, key: str):
    """Value of a passport field: the latest owner revision (StaticRevision) wins over the dump."""
    from .dictionary import FIELD_BY_KEY
    rev = raw.get("revisions", {}).get(key)
    if rev:
        return rev.get("value")
    f = FIELD_BY_KEY[key]
    return raw.get(f.node, {}).get(f.prop)


def measurements(bpid: str) -> list[dict[str, Any]]:
    rows = get_graph().read(
        """
        MATCH (m:Measurement {batteryPassportId: $b})
        OPTIONAL MATCH (m)-[:MEASURED_BY]->(u:User)
        RETURN properties(m) AS m, u.displayName AS author, u.role AS authorRole
        """, b=bpid)
    out = [{**r["m"], "author": r["author"] or ("BMS" if r["m"].get("source") == "BMS" else None),
            "authorRole": r["authorRole"]} for r in rows]
    out.sort(key=lambda x: (x.get("measuredAt", ""), x.get("seq", 0)))
    return out


def latest(ms: list[dict], attribute: str, module_index: Optional[int] = None) -> Optional[dict]:
    hit = None
    for m in ms:
        if m.get("attribute") == attribute and m.get("moduleIndex") == module_index:
            hit = m
    return hit


def modules(bpid: str) -> list[dict[str, Any]]:
    rows = get_graph().read(
        """
        MATCH (:BatteryInstance {batteryPassportId: $b})-[:HAS_MODULE]->(m:Module)
        OPTIONAL MATCH (m)-[:HAS_INSPECTION]->(i:Inspection)
        OPTIONAL MATCH (i)-[:BY]->(u:User)
        RETURN properties(m) AS m, collect({i: properties(i), author: u.displayName}) AS insp
        """, b=bpid)
    out = []
    for r in rows:
        insp = [dict(x["i"], author=x["author"]) for x in r["insp"] if x.get("i")]
        insp.sort(key=lambda x: x.get("inspectedAt", ""))
        for i in insp:
            if isinstance(i.get("defects"), str):
                try:
                    i["defects"] = json.loads(i["defects"])
                except ValueError:
                    pass
        out.append({**r["m"], "inspections": insp})
    out.sort(key=lambda x: x["index"])
    return out
