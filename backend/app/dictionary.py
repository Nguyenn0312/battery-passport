"""Data dictionary: the single place where node, relationship and property names live.

Names of the organisers' dump follow Figure 1 of the brief. If the real dump differs,
change them here only (implementation note of the system design).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# ---- Organisers' dump (what the battery is) -------------------------------------------
COMPANY, TYPE, MODEL, BATTERY = "Company", "Type", "Model", "BatteryInstance"
ECONOMIC_OPERATOR = "EconomicOperator"
COMPOSITION, ANODE, CATHODE, ELECTROLYTE = "Composition", "Anode", "Cathode", "Electrolyte"
STATIC_PERFORMANCE, STATIC_DURABILITY = "StaticPerformance", "StaticDurability"
CIRCULARITY, CERTIFICATION, CARBON_FOOTPRINT = "Circularity", "Certification", "CarbonFootprint"
DYNAMIC_PERFORMANCE, DYNAMIC_DURABILITY = "DynamicPerformance", "DynamicDurability"

# ---- Team extension (what has happened to it) -----------------------------------------
ORGANIZATION, USER, EVENT, EVENT_CHAIN = "Organization", "User", "Event", "EventChain"
MODULE, MEASUREMENT, NOTIFICATION = "Module", "Measurement", "Notification"
STATUS_CHANGE_REQUEST, TRANSFER_ORDER, ACCIDENT_REPORT = "StatusChangeRequest", "TransferOrder", "AccidentReport"
INSPECTION, DECISION_CRITERIA, RECYCLING_DECISION, MARKET_DEMAND = (
    "Inspection", "DecisionCriteria", "RecyclingDecision", "MarketDemand")
STATIC_REVISION = "StaticRevision"

ROLES = ("owner", "client", "garage", "sorting")
ROLE_LABEL = {"owner": "Battery Passport owner", "client": "Client", "garage": "Garage",
              "sorting": "Sorting centre", "public": "Public"}
ORG_TYPES = ("MANUFACTURER", "GARAGE", "SORTING_CENTRE")

STATUS_ORIGINAL, STATUS_WASTE = "Original", "Waste"
SOURCES = ("BMS", "GARAGE", "SORTING_CENTER")
SOURCE_BY_ROLE = {"garage": "GARAGE", "sorting": "SORTING_CENTER"}


@dataclass(frozen=True)
class Field:
    key: str
    attr: str  # Battery Pass longlist number, e.g. "#57"
    label: str
    section: str
    node: str  # key of the raw dict returned by repo.load_raw
    prop: str
    unit: Optional[str] = None
    dynamic: bool = False  # latest Measurement overrides the dump value
    kind: str = "text"  # text | number | date | url | materials


SECTIONS = {
    "identification": "Identification",
    "performance": "Performance and health",
    "durability": "Durability and events",
    "materials": "Materials and composition",
    "circularity": "Dismantling and safety",
    "environment": "Environment",
}

FIELDS: list[Field] = [
    Field("batteryPassportId", "#1", "Battery passport identifier", "identification", "b", "batteryPassportId"),
    Field("batteryId", "#2", "Battery identifier", "identification", "b", "batteryId"),
    Field("manufacturer", "#4", "Manufacturer", "identification", "eo", "name"),
    Field("manufacturerAddress", "#4", "Manufacturer address", "identification", "eo", "address"),
    Field("manufacturerEmail", "#4", "Manufacturer contact", "identification", "eo", "email"),
    Field("manufacturingDate", "#6", "Manufacturing date", "identification", "b", "manufacturingDate", kind="date"),
    Field("putIntoServiceDate", "#7", "Putting into service", "identification", "b", "putIntoServiceDate", kind="date"),
    Field("warrantyUntil", "#8", "Warranty until", "identification", "dd", "warranty", kind="date"),
    Field("category", "#9", "Battery category", "identification", "type", "name"),
    Field("status", "#11", "Battery status", "identification", "b", "status"),
    Field("ratedCapacity", "#52", "Rated capacity", "performance", "sp", "ratedCapacity", "Ah", kind="number"),
    Field("remainingCapacity", "#53", "Remaining capacity", "performance", "dp", "remainingCapacity", "Ah", True, "number"),
    Field("certifiedUsableEnergy", "#55", "Certified usable energy", "performance", "sp", "certifiedUsableEnergy", "kWh", kind="number"),
    Field("soce", "#57", "State of certified energy (SOCE)", "performance", "dp", "soce", "%", True, "number"),
    Field("soc", "#58", "State of charge (SoC)", "performance", "dp", "soc", "%", True, "number"),
    Field("minVoltage", "#59", "Minimum voltage", "performance", "sp", "minimalVoltage", "V", kind="number"),
    Field("nominalVoltage", "#59", "Nominal voltage", "performance", "sp", "nominalVoltage", "V", kind="number"),
    Field("maxVoltage", "#59", "Maximum voltage", "performance", "sp", "maximalVoltage", "V", kind="number"),
    Field("originalPower", "#62", "Original power capability", "performance", "sp", "originalPowerCapability", "W", kind="number"),
    Field("remainingPower", "#63", "Remaining power capability", "performance", "dp", "remainingPowerCapability", "W", True, "number"),
    Field("moduleInitialResistance", "#74", "Initial module resistance", "performance", "sp", "initialModuleResistance", "Ω", kind="number"),
    Field("moduleResistanceLimit", "#74", "Manufacturer resistance limit", "performance", "sp", "moduleResistanceLimit", "Ω", kind="number"),
    Field("expectedCycles", "#77", "Expected lifetime", "durability", "sd", "expectedBatteryLifetimeCycles", "cycles", kind="number"),
    Field("cycles", "#78", "Full charge/discharge cycles", "durability", "dd", "cycles", "cycles", True, "number"),
    Field("tempAvg", "#84", "Average temperature", "durability", "dd", "tempAvg", "°C", True, "number"),
    Field("tempMin", "#84", "Minimum temperature", "durability", "dd", "tempMin", "°C", True, "number"),
    Field("tempMax", "#84", "Maximum temperature", "durability", "dd", "tempMax", "°C", True, "number"),
    Field("deepDischargeEvents", "#91", "Deep discharge events", "durability", "dd", "deepDischargeEvents", None, True, "number"),
    Field("overchargeEvents", "#91", "Overcharge events", "durability", "dd", "overchargeEvents", None, True, "number"),
    Field("accidentInfo", "#93", "Information on accidents", "durability", "dd", "accidents", None, True, "url"),
    Field("chemistry", "#31", "Battery chemistry", "materials", "comp", "batteryChemistry"),
    Field("criticalRawMaterials", "#32", "Critical raw materials", "materials", "comp", "criticalRawMaterials"),
    Field("cathodeMaterials", "#33", "Cathode materials", "materials", "cathode", "materials", kind="materials"),
    Field("anodeMaterials", "#33", "Anode materials", "materials", "anode", "materials", kind="materials"),
    Field("electrolyteMaterials", "#33", "Electrolyte materials", "materials", "electrolyte", "materials", kind="materials"),
    Field("hazardousSubstances", "#34", "Hazardous substances", "materials", "comp", "hazardousSubstances"),
    Field("dismantlingInfo", "#36", "Dismantling manual", "circularity", "circ", "dismantlingInfo", kind="url"),
    Field("partNumbers", "#37", "Part numbers", "circularity", "circ", "partNumbers", kind="url"),
    Field("sparePartsSource", "#38", "Sources of spare parts", "circularity", "circ", "sparePartsSource"),
    Field("safetyMeasures", "#39", "Safety measures", "circularity", "circ", "safetyMeasures", kind="url"),
    Field("carbonFootprint", "#19", "Carbon footprint", "environment", "cf", "carbonFootprintDeclared", "kg CO2e/kWh", kind="number"),
    Field("carbonFootprintClass", "#24", "Carbon footprint class", "environment", "cf", "performanceClass"),
]
FIELD_BY_KEY = {f.key: f for f in FIELDS}

# Attributes that may be recorded as a Measurement (append-only), with their unit.
MEASURABLE = {
    "soce": ("#57", "%"), "remainingCapacity": ("#53", "Ah"), "soc": ("#58", "%"),
    "remainingPower": ("#63", "W"), "cycles": ("#78", "cycles"), "tempAvg": ("#84", "°C"),
    "tempMin": ("#84", "°C"), "tempMax": ("#84", "°C"), "deepDischargeEvents": ("#91", None),
    "overchargeEvents": ("#91", None), "accidentInfo": ("#93", None),
    # module level
    "resistanceIncrease": ("#75", "%"),
}
MODULE_ATTRIBUTES = {"resistanceIncrease"}

# Static data the owner may revise (stored as StaticRevision, the dump is never touched)
EDITABLE_STATIC = {"warrantyUntil", "carbonFootprintClass", "dismantlingInfo", "partNumbers",
                   "sparePartsSource", "safetyMeasures", "hazardousSubstances", "putIntoServiceDate"}
