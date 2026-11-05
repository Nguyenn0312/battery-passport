"""Role filtering driven by ONE configuration table: data/access_matrix.csv.

The table is exported from the team's "Access matrix" tab. For each longlist attribute
and stakeholder it says Reading / Receiving / Editing / Transmitting. The API returns
only what the table allows; the interface never hides data itself.
"""
from __future__ import annotations

import csv
from functools import lru_cache

from .config import settings

STAKEHOLDER_ROLE = {
    "Battery Passport owner (manufacturer)": "owner",
    "Car owner": "client",
    "Garage (mechanic)": "garage",
    "Sorting center": "sorting",
}
RIGHT_COLUMNS = {"Reading": "R", "Receiving": "V", "Editing": "E", "Transmitting": "T"}


@lru_cache(maxsize=1)
def matrix() -> dict[str, dict]:
    out: dict[str, dict] = {}
    path = settings.data_dir / "access_matrix.csv"
    with path.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            attr = row["Attribute ID"].strip()
            entry = out.setdefault(attr, {
                "attribute": row["Attribute"], "category": row["Category"],
                "level": row["Regulation access level"].strip(), "node": row["Neo4j node"],
                "staticDynamic": row["Static / Dynamic"], "rights": {}})
            role = STAKEHOLDER_ROLE.get(row["Stakeholder"].strip())
            if role:
                entry["rights"][role] = {c for col, c in RIGHT_COLUMNS.items() if row.get(col) == "Yes"}
    return out


def level(attr: str) -> str:
    # Attributes absent from the matrix (e.g. #55, used by the carbon criterion) are public
    # in the Battery Pass longlist.
    return matrix().get(attr, {}).get("level", "Public")


def is_public(attr: str) -> bool:
    return level(attr) == "Public"


def rights(role: str, attr: str) -> set[str]:
    return matrix().get(attr, {}).get("rights", {}).get(role, set())


def can_read(role: str | None, attr: str, in_scope: bool) -> bool:
    if is_public(attr):
        return True
    if not role or not in_scope:
        return False
    if role == "owner":  # "All data for its own batteries"
        return True
    return "R" in rights(role, attr)


def can_edit(role: str, attr: str) -> bool:
    return "E" in rights(role, attr)


def summary() -> list[dict]:
    return [{"attribute": a, **{k: v for k, v in e.items() if k != "rights"},
             "rights": {r: "".join(sorted(s)) for r, s in e["rights"].items()}} for a, e in matrix().items()]
