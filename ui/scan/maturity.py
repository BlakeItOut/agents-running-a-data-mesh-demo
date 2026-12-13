"""Claim labels for the Opportunity Scan.

MATURITY.md (open PR #40; the same level names are the rule this screen
follows) allows a claim to be presented as proven only at M3 or M4.
A composite claim stays provisional when any cited input is below M3.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PROVEN_LEVELS = frozenset({"M3", "M4"})

# Products the ranked cards cite. All four must be proven for a card to be proven.
INPUT_IDS = (
    "detroit.transit.enriched.vehicle_positions",
    "detroit.portal.schools",
    "detroit.portal.bus_stops",
    "detroit.portal.parcels",
)

_PROPERTY = re.compile(r"^\s*-\s*property:\s*(\S+)\s*$")
_VALUE = re.compile(r"^\s*value:\s*(.*)$")


@dataclass(frozen=True)
class Product:
    product_id: str
    name: str
    role: str
    maturity: str
    claim_status: str
    evidence: str

    def to_dict(self) -> dict:
        return {
            "product_id": self.product_id,
            "name": self.name,
            "role": self.role,
            "maturity": self.maturity,
            "claim_status": self.claim_status,
            "evidence": self.evidence,
        }


def claim_status(maturity: str) -> str:
    token = (maturity or "").strip().upper()
    return "proven" if token in PROVEN_LEVELS else "provisional"


def composite_claim_status(inputs: list[Product]) -> str:
    if inputs and all(item.claim_status == "proven" for item in inputs):
        return "proven"
    return "provisional"


def _custom_properties(text: str) -> dict[str, str]:
    props: dict[str, str] = {}
    in_custom = False
    current: str | None = None
    for line in text.splitlines():
        if re.match(r"^customProperties:\s*$", line):
            in_custom = True
            current = None
            continue
        if in_custom and line and not line.startswith((" ", "\t", "-", "#")):
            in_custom = False
            current = None
        if not in_custom:
            continue
        prop = _PROPERTY.match(line)
        if prop:
            current = prop.group(1)
            continue
        val = _VALUE.match(line)
        if val and current:
            raw = val.group(1).strip().strip("\"'")
            if raw and raw not in {">", "|", ">-", "|-", ">+", "|+"}:
                props[current] = raw
            current = None
    return props


def odps_maturity_by_product_key(repo_root: Path) -> dict[str, str]:
    """Read customProperties productKey -> maturity from ODPS manifests."""
    found: dict[str, str] = {}
    base = repo_root / "data-products"
    if not base.is_dir():
        return found
    for path in sorted(base.rglob("*.odps.yaml")):
        props = _custom_properties(path.read_text(encoding="utf-8"))
        key = props.get("productKey")
        level = props.get("maturity")
        if key and level:
            found[key] = level.strip().upper()
    return found


def _catalog() -> list[dict[str, str]]:
    return [
        {
            "product_id": "detroit.ddot.gtfsrt.vehicles",
            "name": "DDOT GTFS-RT vehicles",
            "role": "upstream",
            "evidence": (
                "Public feed https://www.myddotbus.com/gtfsrt/vehicles. "
                "No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.transit.dim.gtfs_routes",
            "name": "DDOT static GTFS routes",
            "role": "upstream",
            "evidence": (
                "Snapshot data/dimensions/gtfs_routes.json. "
                "Joined on route_id the same way as flink/sql/03_enrich_vehicle_positions.sql. "
                "No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.transit.dim.gtfs_stops",
            "name": "DDOT static GTFS stops",
            "role": "upstream",
            "evidence": (
                "Snapshot data/dimensions/gtfs_stops.json. "
                "Joined on stop_id the same way as the Flink enrichment. "
                "No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.transit.enriched.vehicle_positions",
            "name": "DDOT enriched vehicle positions",
            "role": "input",
            "evidence": (
                "Live GTFS-RT positions enriched in this process with route and stop names. "
                "The Kafka topic detroit.transit.enriched.vehicle_positions is the Flink product. "
                "This UI does not read the cluster (no Kafka credentials in the UI process). "
                "No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.portal.schools",
            "name": "Detroit schools",
            "role": "input",
            "evidence": (
                "City portal snapshot data/dimensions/schools.json "
                "(Primary and Secondary Schools). No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.portal.bus_stops",
            "name": "Detroit bus stops",
            "role": "input",
            "evidence": (
                "City portal snapshot data/dimensions/bus_stops.json. "
                "No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.portal.parcels",
            "name": "Detroit parcels",
            "role": "input",
            "evidence": (
                "City portal snapshot data/dimensions/parcels.json.gz "
                "(Parcels Current, centroid). No ODPS manifest, so the level stays M0."
            ),
        },
        {
            "product_id": "detroit.opportunity.scan",
            "name": "Detroit Opportunity Scan",
            "role": "composite",
            "evidence": (
                "Composite computed in this UI from the four input products. "
                "It is not an ODPS manifest. A ranked claim is proven only when "
                "every input it cites is M3 or M4."
            ),
        },
    ]


def resolve_products(
    repo_root: Path,
    overrides: dict[str, str] | None = None,
) -> list[Product]:
    """Catalog levels, replaced by ODPS productKey maturity when a manifest exists."""
    claimed = odps_maturity_by_product_key(repo_root)
    overrides = overrides or {}
    products: list[Product] = []
    for row in _catalog():
        product_id = row["product_id"]
        if product_id in overrides:
            maturity = overrides[product_id].strip().upper()
            evidence = row["evidence"] + f" Level override for this run: {maturity}."
        elif product_id in claimed:
            maturity = claimed[product_id]
            evidence = (
                row["evidence"]
                + f" ODPS customProperties.maturity for productKey {product_id} is {maturity}."
            )
        else:
            maturity = "M0"
            evidence = row["evidence"]
        products.append(
            Product(
                product_id=product_id,
                name=row["name"],
                role=row["role"],
                maturity=maturity,
                claim_status=claim_status(maturity),
                evidence=evidence,
            )
        )
    return products
