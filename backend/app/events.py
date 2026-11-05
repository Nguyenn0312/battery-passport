"""Shared layer, part 2: append-only event log with a hash chain.

    h_n = SHA256(payload_n || h_(n-1)),   h_0 = 0...0

One chain per battery (chainId = batteryPassportId) plus a SYSTEM chain for shared
configuration (decision criteria, market demand). Each event may carry the digest of
the append-only node it created (Measurement, Inspection, ...), so silently editing
that node is detected as well as editing the event itself.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from .db import Tx, clean

ZERO = "0" * 64
SYSTEM_CHAIN = "SYSTEM"
DIGESTED = {"Measurement": "measurementId", "Inspection": "inspectionId", "AccidentReport": "reportId",
            "RecyclingDecision": "decisionId", "StaticRevision": "revisionId",
            "ClientConsent": "consentId"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def digest(props: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(props).encode()).hexdigest()


def _payload(e: dict[str, Any]) -> str:
    keys = ("chainId", "seq", "type", "at", "actorId", "actorRole", "batteryPassportId", "data")
    return canonical({k: e.get(k) for k in keys})


def chain_hash(e: dict[str, Any], prev_hash: str) -> str:
    return hashlib.sha256((_payload(e) + prev_hash).encode()).hexdigest()


def append_event(tx: Tx, event_type: str, actor: Optional[dict], data: dict[str, Any] | None = None,
                 battery: Optional[str] = None, subject: Optional[tuple[str, dict]] = None,
                 at: Optional[str] = None) -> dict[str, Any]:
    """Append one event to the battery chain (or SYSTEM chain) inside the caller's transaction."""
    chain_id = battery or SYSTEM_CHAIN
    data = dict(data or {})
    if subject:
        label, props = subject
        data["subject"] = {"label": label, "id": props[DIGESTED[label]], "digest": digest(props)}
    # Incrementing the chain head takes a write lock: events of one chain are serialised.
    head = tx.run(
        """
        MERGE (c:EventChain {chainId: $cid})
        ON CREATE SET c.seq = 0, c.head = $zero
        SET c.seq = c.seq + 1
        RETURN c.seq AS seq, c.head AS head
        """, cid=chain_id, zero=ZERO)[0]
    event = clean({
        "eventId": str(uuid.uuid4()), "chainId": chain_id, "seq": head["seq"], "type": event_type,
        "at": at or now_iso(), "actorId": (actor or {}).get("userId", "system"),
        "actorRole": (actor or {}).get("role", "system"), "actorName": (actor or {}).get("displayName", "System"),
        "batteryPassportId": battery, "data": canonical(data), "prevHash": head["head"],
    })
    event["hash"] = chain_hash(event, head["head"])
    tx.run("MATCH (c:EventChain {chainId: $cid}) SET c.head = $h", cid=chain_id, h=event["hash"])
    tx.run("CREATE (e:Event) SET e = $props", props=event)
    if head["seq"] > 1:
        tx.run("""MATCH (e:Event {eventId: $id}) MATCH (p:Event {chainId: $cid, seq: $prev})
                  CREATE (e)-[:PREVIOUS]->(p)""", id=event["eventId"], cid=chain_id, prev=head["seq"] - 1)
    if battery:
        tx.run("""MATCH (b:BatteryInstance {batteryPassportId: $bpid}) MATCH (e:Event {eventId: $id})
                  CREATE (b)-[:HAS_EVENT]->(e)""", bpid=battery, id=event["eventId"])
    if actor and actor.get("userId"):
        tx.run("""MATCH (e:Event {eventId: $id}) MATCH (u:User {userId: $uid})
                  CREATE (e)-[:BY]->(u)""", id=event["eventId"], uid=actor["userId"])
    return event


def list_events(graph, chain_id: str) -> list[dict[str, Any]]:
    rows = graph.read("MATCH (e:Event {chainId: $cid}) RETURN properties(e) AS e ORDER BY e.seq", cid=chain_id)
    out = []
    for r in rows:
        e = r["e"]
        try:
            e["dataParsed"] = json.loads(e.get("data") or "{}")
        except ValueError:
            e["dataParsed"] = {}
        out.append(e)
    return out


def verify_chain(graph, chain_id: str) -> dict[str, Any]:
    """Recompute the whole chain; report the first event whose content or links were changed."""
    events = list_events(graph, chain_id)
    prev = ZERO
    for i, e in enumerate(events):
        problem = None
        if e.get("seq") != i + 1:
            problem = f"sequence gap: expected {i + 1}, found {e.get('seq')}"
        elif e.get("prevHash") != prev:
            problem = "previous-hash link broken"
        elif chain_hash(e, prev) != e.get("hash"):
            problem = "event content changed after it was written"
        else:
            subj = e["dataParsed"].get("subject")
            if subj and subj.get("label") in DIGESTED:
                label = subj["label"]
                rows = graph.read(f"MATCH (n:{label} {{{DIGESTED[label]}: $id}}) RETURN properties(n) AS n", id=subj["id"])
                if not rows:
                    problem = f"{label} {subj['id']} referenced by the event is missing"
                elif digest(rows[0]["n"]) != subj["digest"]:
                    problem = f"{label} {subj['id']} changed after it was recorded"
        if problem:
            return {"chainId": chain_id, "valid": False, "length": len(events), "checked": i,
                    "firstBrokenEvent": {"seq": e.get("seq"), "eventId": e.get("eventId"), "type": e.get("type"),
                                         "at": e.get("at"), "problem": problem}}
        prev = e["hash"]

    result = {"chainId": chain_id, "valid": True, "length": len(events), "checked": len(events),
              "head": prev, "firstBrokenEvent": None}
    if chain_id != SYSTEM_CHAIN:
        # The only dump property the app writes is `status`: it must match the log.
        expected = None
        last_evt = None
        for e in events:
            d = e["dataParsed"]
            if "toStatus" in d:
                expected, last_evt = d["toStatus"], e
            elif e["type"] == "SEEDED" and "status" in d:
                expected, last_evt = d["status"], e
        rows = graph.read("MATCH (b:BatteryInstance {batteryPassportId: $b}) RETURN b.status AS s", b=chain_id)
        actual = rows[0]["s"] if rows else None
        if expected is not None and actual != expected:
            result.update(valid=False, firstBrokenEvent={
                "seq": last_evt["seq"], "eventId": last_evt["eventId"], "type": last_evt["type"], "at": last_evt["at"],
                "problem": f"BatteryInstance.status is '{actual}' but the log says '{expected}'"})
    return result
