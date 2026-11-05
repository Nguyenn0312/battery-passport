"""Seed script: load the dataset into Neo4j.

  * Dump part (Company > Type > Model > BatteryInstance and the model / individual data of
    Figure 1): matched by batteryPassportId and created only when missing, so the real
    organisers' dump can be loaded first and this script then only adds the extension.
  * Extension: organisations, users, modules, BMS measurements, inspections, decision
    criteria, market demand, and one hash-chained Event for every change.

Usage:  python -m app.seed [--reset]      (--reset wipes the whole database first)
"""
from __future__ import annotations

import argparse
import csv
import uuid
from typing import Any

from .config import settings
from .db import clean, get_graph
from .events import append_event
from .security import hash_password

ORGANIZATIONS = [
    {"orgId": "voltara", "name": "Voltara Battery Systems SAS", "type": "MANUFACTURER", "city": "Lyon"},
    {"orgId": "garage-01", "name": "Garage Martin Électrique", "type": "GARAGE", "city": "Paris 15e"},
    {"orgId": "garage-02", "name": "Atelier Rive Droite", "type": "GARAGE", "city": "Lyon"},
    {"orgId": "sorting-01", "name": "ReVolt Sorting Centre", "type": "SORTING_CENTRE", "city": "Gennevilliers",
     "approved": True},
    {"orgId": "sorting-02", "name": "Circulo Tri Nord", "type": "SORTING_CENTRE", "city": "Lille", "approved": True},
]

DEMO_PASSWORD = "demo1234"
USERS = [
    {"userId": "u-owner", "email": "owner@voltara.example", "role": "owner", "displayName": "Claire Dubois", "org": "voltara"},
    {"userId": "u-garage1", "email": "garage@martin.example", "role": "garage", "displayName": "Karim Benali", "org": "garage-01"},
    {"userId": "u-garage2", "email": "garage@rivedroite.example", "role": "garage", "displayName": "Lucie Moreau", "org": "garage-02"},
    {"userId": "u-sorting", "email": "sorting@revolt.example", "role": "sorting", "displayName": "Théo Laurent", "org": "sorting-01"},
    {"userId": "u-sorting2", "email": "sorting@circulo.example", "role": "sorting", "displayName": "Inès Petit", "org": "sorting-02"},
    {"userId": "client-01", "email": "client1@example.com", "role": "client", "displayName": "Client 01", "org": None},
    {"userId": "client-02", "email": "client2@example.com", "role": "client", "displayName": "Client 02", "org": None},
]

BMS_SNAPSHOT_AT = "2026-10-20T08:00:00+00:00"
PACK_MEASUREMENTS = [  # csv column -> (attribute, longlist id, unit)
    ("soce", "soce", "#57", "%"), ("remainingCapacity", "remainingCapacity", "#53", "Ah"),
    ("soc", "soc", "#58", "%"), ("remainingPower", "remainingPower", "#63", "W"),
    ("cycles", "cycles", "#78", "cycles"), ("tempAvg", "tempAvg", "#84", "°C"),
    ("tempMin", "tempMin", "#84", "°C"), ("tempMax", "tempMax", "#84", "°C"),
    ("deepDischargeEvents", "deepDischargeEvents", "#91", None), ("overchargeEvents", "overchargeEvents", "#91", None),
]


def _csv(name: str) -> list[dict[str, str]]:
    with (settings.data_dir / name).open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _num(v: str) -> Any:
    if v in ("", None):
        return None
    f = float(v)
    return int(f) if f.is_integer() and "." not in str(v) else f


def _materials(spec: str) -> tuple[list[str], list[float]]:
    names, pct = [], []
    for item in filter(None, (spec or "").split(";")):
        n, p = item.rsplit(":", 1)
        names.append(n)
        pct.append(float(p))
    return names, pct


def reset(graph) -> None:
    graph.run("MATCH (n) DETACH DELETE n")


def constraints(graph) -> None:
    stmts = [
        "CREATE CONSTRAINT bp_id IF NOT EXISTS FOR (b:BatteryInstance) REQUIRE b.batteryPassportId IS UNIQUE",
        "CREATE CONSTRAINT user_id IF NOT EXISTS FOR (u:User) REQUIRE u.userId IS UNIQUE",
        "CREATE CONSTRAINT user_email IF NOT EXISTS FOR (u:User) REQUIRE u.email IS UNIQUE",
        "CREATE CONSTRAINT org_id IF NOT EXISTS FOR (o:Organization) REQUIRE o.orgId IS UNIQUE",
        "CREATE CONSTRAINT module_id IF NOT EXISTS FOR (m:Module) REQUIRE m.moduleId IS UNIQUE",
        "CREATE CONSTRAINT event_id IF NOT EXISTS FOR (e:Event) REQUIRE e.eventId IS UNIQUE",
        "CREATE CONSTRAINT chain_id IF NOT EXISTS FOR (c:EventChain) REQUIRE c.chainId IS UNIQUE",
        "CREATE CONSTRAINT meas_id IF NOT EXISTS FOR (m:Measurement) REQUIRE m.measurementId IS UNIQUE",
        "CREATE CONSTRAINT demand_id IF NOT EXISTS FOR (d:MarketDemand) REQUIRE d.demandId IS UNIQUE",
        "CREATE INDEX event_chain IF NOT EXISTS FOR (e:Event) ON (e.chainId, e.seq)",
        "CREATE INDEX meas_bp IF NOT EXISTS FOR (m:Measurement) ON (m.batteryPassportId)",
    ]
    for s in stmts:
        try:
            graph.run(s)
        except Exception:  # other Cypher engines (tests) do not support this syntax
            pass


def seed(graph=None, do_reset: bool = False) -> dict[str, int]:
    graph = graph or get_graph()
    if do_reset:
        reset(graph)
    constraints(graph)
    batteries = _csv("batteries.csv")
    # extra In-service batteries for workflow demos (not in the team workbook, so prepare_dataset never overwrites them)
    if (settings.data_dir / "demo_batteries.csv").exists():
        batteries += _csv("demo_batteries.csv")
    ids = [b["batteryPassportId"].strip() for b in batteries]
    if any(not i for i in ids) or len(set(ids)) != len(ids):
        raise SystemExit("batteryPassportId must be non-empty and unique: import stopped")

    # ---- organisations and users ------------------------------------------------------
    users = USERS + _client_accounts(batteries)

    def orgs_users(tx):
        for o in ORGANIZATIONS:
            tx.run("MERGE (o:Organization {orgId: $id}) SET o += $p", id=o["orgId"], p=o)
        for u in users:
            props = {k: v for k, v in u.items() if k != "org"}
            props["passwordHash"] = hash_password(DEMO_PASSWORD)
            tx.run("MERGE (u:User {userId: $id}) SET u += $p", id=u["userId"], p=props)
            if u["org"]:
                tx.run("""MATCH (u:User {userId: $u}) MATCH (o:Organization {orgId: $o})
                          MERGE (u)-[:WORKS_FOR]->(o)""", u=u["userId"], o=u["org"])
    graph.write(orgs_users)

    created = 0
    for row in batteries:
        if graph.read("MATCH (b:BatteryInstance {batteryPassportId: $b})-[:HAS_EVENT]->(:Event {type: 'SEEDED'}) "
                      "RETURN count(*) AS n", b=row["batteryPassportId"])[0]["n"]:
            continue  # already imported, keep its history
        graph.write(lambda tx, r=row: _seed_battery(tx, r))
        created += 1

    inspections = _csv("module_inspections.csv")
    graph.write(lambda tx: _seed_inspections(tx, inspections))
    graph.write(_seed_config)
    return {"batteries": created, "inspections": len(inspections)}


def _client_accounts(batteries: list[dict[str, str]]) -> list[dict]:
    """A test account for every client id used in the CSV files: client-07 -> client7@example.com."""
    known = {u["userId"] for u in USERS}
    out = []
    for cid in sorted({b.get("client", "").strip() for b in batteries} - known - {""}):
        n = cid.split("-")[-1].lstrip("0") or "0"
        out.append({"userId": cid, "email": f"client{n}@example.com", "role": "client",
                    "displayName": f"Client {cid.split('-')[-1]}", "org": None})
    return out


def _seed_battery(tx, r: dict[str, str]) -> None:
    bpid = r["batteryPassportId"]
    model_id = r["modelId"]
    # ---- dump part (created only when missing) ------------------------------------------
    tx.run("MERGE (c:Company {name: $n}) ON CREATE SET c.id = $id", n=r["manufacturerName"], id="company-voltara")
    tx.run("""MERGE (e:EconomicOperator {name: $n})
              ON CREATE SET e.id = 'eo-voltara', e.address = $a, e.country = 'France', e.email = $m,
                            e.phone = '+33 4 00 00 00 00', e.weblink = 'https://voltara-batteries.example'
              WITH e MATCH (c:Company {name: $n}) MERGE (c)-[:HAS_ECONOMIC_OPERATOR]->(e)""",
           n=r["manufacturerName"], a=r["manufacturerAddress"], m=r["manufacturerEmail"])
    tx.run("""MATCH (c:Company {name: $c}) MERGE (t:Type {name: $t}) ON CREATE SET t.id = $code
              MERGE (c)-[:HAS_TYPE]->(t)""", c=r["manufacturerName"], t=r["categoryLabel"], code=r["category"])
    exists = tx.run("MATCH (m:Model {modelId: $m}) RETURN count(m) AS n", m=model_id)[0]["n"]
    if not exists:
        tx.run("""MATCH (t:Type {name: $t}) CREATE (m:Model {modelId: $id, name: $n, id: $id})
                  CREATE (t)-[:HAS_MODEL]->(m)""", t=r["categoryLabel"], id=model_id, n=r["modelName"])
        an, ap = _materials(r["anodeMaterials"])
        ca, cp = _materials(r["cathodeMaterials"])
        el, ep = _materials(r["electrolyteMaterials"])
        tx.run("""
            MATCH (m:Model {modelId: $id})
            CREATE (comp:Composition {composition_id: $id, batteryChemistry: $chem, criticalRawMaterials: $crm,
                                      hazardousSubstances: $haz})
            CREATE (m)-[:HAS_COMPOSITION]->(comp)
            CREATE (comp)-[:HAS_ANODE]->(:Anode {anodeId: $id + '-AN', anodeMaterialsList: $an, percentageList: $ap,
                                                 isRenewable: [x IN $an | false]})
            CREATE (comp)-[:HAS_CATHODE]->(:Cathode {cathodeId: $id + '-CA', cathodeMaterialsList: $ca, percentageList: $cp,
                                                     isRenewable: [x IN $ca | false]})
            CREATE (comp)-[:HAS_ELECTROLYTE]->(:Electrolyte {electrolyteId: $id + '-EL', electrolyteMaterialsList: $el,
                                                             percentageList: $ep, isRenewable: [x IN $el | false]})
            CREATE (m)-[:HAS_STATIC_PERFORMANCE]->(:StaticPerformance {minimalVoltage: $vmin, nominalVoltage: $vnom,
                       maximalVoltage: $vmax, ratedCapacity: $rated, certifiedUsableEnergy: $energy,
                       originalPowerCapability: $power, initialModuleResistance: $r0, moduleResistanceLimit: $rlim})
            CREATE (m)-[:HAS_STATIC_DURABILITY]->(:StaticDurability {expectedBatteryLifetimeCycles: $cycles,
                       cRateRelevantCycleLifeTest: 0.33})
            CREATE (m)-[:HAS_CIRCULARITY]->(:Circularity {extinguishAgent: 'Water (large quantities), class D powder',
                       partNumbers: $parts, dismantlingInfo: $dis, sparePartsSource: $spare, safetyMeasures: $safety})
            CREATE (m)-[:HAS_CERTIFICATION]->(:Certification {separateCollectionSymbol: 'crossed-out wheeled bin',
                       EUDeclarationOfConformityId: 'EU-DoC-' + $id})
            CREATE (cf:CarbonFootprint {carbonFootprintDeclared: $cf, performanceClass: $cfc,
                       linkStudy: 'https://voltara-batteries.example/carbon/' + $id + '.pdf'})
            CREATE (m)-[:HAS_CARBON_FOOTPRINT]->(cf)
            WITH cf MATCH (e:EconomicOperator {name: $eo}) CREATE (e)-[:HAS_CARBON_FOOTPRINT]->(cf)
            """, id=model_id, chem=r["chemistry"], crm=r["criticalRawMaterials"], haz=r["hazardousSubstances"],
               an=an, ap=ap, ca=ca, cp=cp, el=el, ep=ep, vmin=_num(r["minVoltage"]), vnom=_num(r["nominalVoltage"]),
               vmax=_num(r["maxVoltage"]), rated=_num(r["ratedCapacity"]), energy=_num(r["certifiedUsableEnergy"]),
               power=_num(r["originalPower"]), r0=float(r["moduleInitialResistance"]),
               rlim=float(r["moduleResistanceLimit"]), cycles=_num(r["expectedCycles"]), parts=r["partNumbers"],
               dis=r["dismantlingInfo"], spare=r["sparePartsSource"], safety=r["safetyMeasures"],
               cf=float(r["carbonFootprint"]), cfc=r["carbonFootprintClass"], eo=r["manufacturerName"])

    exists = tx.run("MATCH (b:BatteryInstance {batteryPassportId: $b}) RETURN count(b) AS n", b=bpid)[0]["n"]
    if not exists:
        tx.run("""
            MATCH (m:Model {modelId: $model}) MATCH (e:EconomicOperator {name: $eo})
            CREATE (b:BatteryInstance) SET b = $props
            CREATE (m)-[:HAS_BATTERY_INSTANCE]->(b) CREATE (e)-[:BUILD]->(b)
            CREATE (b)-[:HAS_DYNAMIC_PERFORMANCE]->(dp:DynamicPerformance) SET dp = $dp
            CREATE (b)-[:HAS_DYNAMIC_DURABILITY]->(dd:DynamicDurability) SET dd = $dd
            """, model=model_id, eo=r["manufacturerName"],
               props=clean({"batteryId": r["batteryId"], "batteryPassportId": bpid, "status": r["status"],
                            "manufacturingDate": r["manufacturingDate"], "putIntoServiceDate": r["putIntoServiceDate"] or None}),
               dp=clean({"soce": _num(r["soce"]), "soc": _num(r["soc"]), "remainingCapacity": _num(r["remainingCapacity"]),
                         "remainingPowerCapability": _num(r["remainingPower"])}),
               dd=clean({"warranty": r["warrantyUntil"], "accidents": r["accidentInfo"] or None,
                         "cycles": _num(r["cycles"]), "tempAvg": _num(r["tempAvg"]), "tempMin": _num(r["tempMin"]),
                         "tempMax": _num(r["tempMax"]), "deepDischargeEvents": _num(r["deepDischargeEvents"]),
                         "overchargeEvents": _num(r["overchargeEvents"])}))

    # ---- extension ---------------------------------------------------------------------
    tx.run("""MATCH (o:Organization {orgId: 'voltara'}) MATCH (e:EconomicOperator {name: $eo})
              MERGE (o)-[:REPRESENTS]->(e)""", eo=r["manufacturerName"])
    tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (o:Organization {orgId: $o})
              MERGE (b)-[:LOCATED_AT]->(o)""", b=bpid, o=r["location"])
    if r["client"]:
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) MATCH (u:User {userId: $u})
                  MERGE (u)-[:OWNS]->(b)""", b=bpid, u=r["client"])
    append_event(tx, "SEEDED", None, {"status": r["status"], "location": r["location"], "source": "dataset import",
                                      "model": model_id}, battery=bpid, at=BMS_SNAPSHOT_AT)
    for i in range(1, 6):
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b})
                  MERGE (m:Module {moduleId: $mid}) ON CREATE SET m.index = $i, m.batteryPassportId = $b
                  MERGE (b)-[:HAS_MODULE]->(m)""", b=bpid, mid=f"{bpid}-M{i}", i=i)

    # BMS snapshot: one Measurement (source BMS) per value, each with its event
    items = [(attr, aid, unit, _num(r[col]), None) for col, attr, aid, unit in PACK_MEASUREMENTS if r.get(col) != ""]
    items += [("resistanceIncrease", "#75", "%", float(r[f"m{i}ResistanceIncrease"]), i) for i in range(1, 6)]
    for attr, aid, unit, value, idx in items:
        m = clean({"measurementId": str(uuid.uuid4()), "batteryPassportId": bpid, "attribute": attr, "attributeId": aid,
                   "value": value, "unit": unit, "moduleIndex": idx, "source": "BMS", "measuredAt": BMS_SNAPSHOT_AT})
        if idx:
            tx.run("""MATCH (mod:Module {moduleId: $mid}) CREATE (m:Measurement) SET m = $p
                      CREATE (mod)-[:HAS_MEASUREMENT]->(m)""", mid=f"{bpid}-M{idx}", p=m)
        else:
            tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $b}) CREATE (m:Measurement) SET m = $p
                      CREATE (b)-[:HAS_MEASUREMENT]->(m)""", b=bpid, p=m)
        append_event(tx, "MEASUREMENT_RECORDED", None, {"attribute": attr, "attr": aid, "value": value,
                                                        "moduleIndex": idx, "source": "BMS"},
                     battery=bpid, subject=("Measurement", m), at=BMS_SNAPSHOT_AT)


def _seed_inspections(tx, rows: list[dict[str, str]]) -> None:
    actor = {"userId": "u-sorting", "role": "sorting", "displayName": "Théo Laurent"}
    for r in rows:
        mid = f"{r['batteryPassportId']}-M{r['moduleIndex']}"
        if tx.run("MATCH (:Module {moduleId: $m})-[:HAS_INSPECTION]->(i:Inspection) RETURN count(i) AS n", m=mid)[0]["n"]:
            continue
        at = f"{r['inspectedAt']}T10:00:00+00:00"
        insp = {"inspectionId": str(uuid.uuid4()), "batteryPassportId": r["batteryPassportId"], "moduleId": mid,
                "moduleIndex": int(r["moduleIndex"]), "severity": r["severity"], "description": r["description"],
                "inspectedAt": at, "authorId": actor["userId"]}
        tx.run("""MATCH (m:Module {moduleId: $m}) MATCH (u:User {userId: $u})
                  CREATE (i:Inspection) SET i = $p CREATE (m)-[:HAS_INSPECTION]->(i) CREATE (i)-[:BY]->(u)""",
               m=mid, u=actor["userId"], p=insp)
        append_event(tx, "INSPECTION_RECORDED", actor, {"moduleId": mid, "severity": r["severity"]},
                     battery=r["batteryPassportId"], subject=("Inspection", insp), at=at)


def _seed_config(tx) -> None:
    if tx.run("MATCH (c:DecisionCriteria) RETURN count(c) AS n")[0]["n"] == 0:
        for pos, c in enumerate(_csv("decision_criteria.csv")):
            tx.run("CREATE (c:DecisionCriteria) SET c = $p", p={
                "key": c["key"], "label": c["label"], "inputs": c["inputs"], "rule": c["rule"], "position": pos,
                "weight": float(c["weight"]), "safetyFirstWeight": float(c["safetyFirstWeight"])})
        tx.run("""CREATE (p:DecisionCriteria:DecisionParameters {key: '_parameters', label: 'Parameters',
                  sMin: 30.0, maxFaultyRemanufacture: 2.0, tempLimit: 45.0})""")
        append_event(tx, "CRITERIA_SEEDED", None, {"source": "decision_criteria.csv"})
    for d in _csv("market_demand.csv"):
        if tx.run("MATCH (m:MarketDemand {demandId: $d}) RETURN count(m) AS n", d=d["demandId"])[0]["n"]:
            continue
        props = {"demandId": d["demandId"], "option": d["option"], "useCase": d["useCase"], "company": d["company"],
                 "location": d["location"], "categoriesAccepted": d["categoriesAccepted"].split(";"),
                 "chemistry": d["chemistry"], "minSoce": float(d["minSoce"]), "capacityKwh": float(d["capacityKwh"]),
                 "deadline": d["deadline"], "open": True}
        tx.run("CREATE (m:MarketDemand) SET m = $p", p=props)
        append_event(tx, "MARKET_DEMAND_ADDED", None, {"demandId": d["demandId"], "demand": props})


def is_empty(graph=None) -> bool:
    graph = graph or get_graph()
    return graph.read("MATCH (b:BatteryInstance)-[:HAS_EVENT]->() RETURN count(b) AS n")[0]["n"] == 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="wipe the database before seeding")
    args = ap.parse_args()
    g = get_graph()
    g.wait_until_ready()
    print(seed(g, do_reset=args.reset))
