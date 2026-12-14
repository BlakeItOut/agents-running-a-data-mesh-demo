"""Assemble one Opportunity Scan snapshot from dimensions, vehicles, and levers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from .dimensions import Dimensions
from .maturity import Product, composite_claim_status, resolve_products
from .score import Levers, clamp_levers, opportunity_score, scoring_document
from .spatial import LAND_BANK, haversine_m

FEED_LIMIT = 15
PIN_SCHOOLS = 12
PINS_PER_SCHOOL = 15

# Shown on the page. The public feed is not the Flink Kafka product.
NOT_KAFKA_LABEL = (
    "Source: public DDOT GTFS-RT (https://www.myddotbus.com/gtfsrt/vehicles), "
    "joined in this process to local GTFS files. "
    "Not the Kafka topic detroit.transit.enriched.vehicle_positions. "
    "Schools, stops, and parcels are committed dimension snapshots. "
    "Opportunity ranks are computed on this page."
)


def screen_label(vehicle_meta: dict | None, vehicle_count: int) -> str:
    """Sentence the page shows for where the pins and ranks came from."""
    meta = vehicle_meta or {}
    if meta.get("kafka_topic_read") is True:
        topic = meta.get("topic") or "detroit.transit.enriched.vehicle_positions"
        fetched = meta.get("fetched_at") or "unknown time"
        return (
            f"Source: Kafka topic {topic} ({vehicle_count} records at {fetched}). "
            "Schools, stops, and parcels are committed dimension snapshots. "
            "Opportunity ranks are computed on this page."
        )
    return NOT_KAFKA_LABEL


_TOKEN = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "around",
        "at",
        "before",
        "best",
        "city",
        "clear",
        "detroit",
        "for",
        "from",
        "has",
        "have",
        "in",
        "near",
        "next",
        "of",
        "on",
        "opportunity",
        "opportunities",
        "or",
        "school",
        "schools",
        "should",
        "show",
        "the",
        "this",
        "to",
        "week",
        "what",
        "where",
        "with",
    }
)

LINEAGE_EDGES = (
    ("detroit.ddot.gtfsrt.vehicles", "detroit.transit.enriched.vehicle_positions", "positions"),
    ("detroit.transit.dim.gtfs_routes", "detroit.transit.enriched.vehicle_positions", "route_id"),
    ("detroit.transit.dim.gtfs_stops", "detroit.transit.enriched.vehicle_positions", "stop_id"),
    ("detroit.transit.enriched.vehicle_positions", "detroit.opportunity.scan", "vehicles within radius"),
    ("detroit.portal.schools", "detroit.opportunity.scan", "school cluster"),
    ("detroit.portal.bus_stops", "detroit.opportunity.scan", "stops within radius"),
    ("detroit.portal.parcels", "detroit.opportunity.scan", "land bank and vacant"),
)


def prompt_tokens(prompt: str) -> list[str]:
    tokens = []
    for token in _TOKEN.findall((prompt or "").casefold()):
        if token in _STOPWORDS or len(token) < 3:
            continue
        tokens.append(token)
    return tokens


def filter_schools(schools: list[dict], prompt: str) -> tuple[list[dict], list[str]]:
    tokens = prompt_tokens(prompt)
    notes: list[str] = []
    text = (prompt or "").strip()
    if text:
        notes.append(f"Question recorded: {text}")
    if not tokens:
        if text:
            notes.append("No school, address, or ZIP token in that question. Ranking stays citywide.")
        return list(schools), notes
    matched = []
    for school in schools:
        haystack = f"{school['name']} {school['address']} {school['zip_code']}".casefold()
        if all(token in haystack for token in tokens):
            matched.append(school)
    if not matched:
        notes.append(
            "No school, address, or ZIP matched those words. Ranking stays citywide."
        )
        return list(schools), notes
    noun = "school cluster" if len(matched) == 1 else "school clusters"
    notes.append(f"Filtered to {len(matched)} {noun} matching {', '.join(tokens)}.")
    return matched, notes


def _vehicles_near(school: dict, vehicles: list[dict], radius_m: int) -> tuple[int, list[str]]:
    count = 0
    examples: list[str] = []
    for vehicle in vehicles:
        if haversine_m(school["lat"], school["lon"], vehicle["lat"], vehicle["lon"]) > radius_m:
            continue
        count += 1
        if len(examples) < 3 and vehicle.get("vehicle_id"):
            examples.append(str(vehicle["vehicle_id"]))
    return count, examples


def _by_id(products: list[Product]) -> dict[str, Product]:
    return {product.product_id: product for product in products}


def _evidence(product: Product, fact: str, examples: list[str] | None = None) -> dict:
    row = {
        "product_id": product.product_id,
        "product_name": product.name,
        "maturity": product.maturity,
        "claim_status": product.claim_status,
        "fact": fact,
    }
    if examples:
        row["examples"] = examples
    return row


def _trust(products: list[Product]) -> dict:
    inputs = [product for product in products if product.role == "input"]
    status = composite_claim_status(inputs)
    below = [product.product_id for product in inputs if product.claim_status != "proven"]
    proven = [product.product_id for product in inputs if product.claim_status == "proven"]
    if status == "proven":
        detail = (
            "Every scan input is M3 or M4. Ranked claims on this screen are proven. "
            "MATURITY.md is the rule: M0, M1, and M2 stay provisional."
        )
        headline = "Proven"
    else:
        detail = (
            "MATURITY.md presents a claim as proven only when its product is M3 or M4. "
            "This composite stays provisional while any input is below M3. "
            f"Below M3: {', '.join(below)}."
        )
        headline = "Provisional"
    return {
        "headline": headline,
        "claim_status": status,
        "detail": detail,
        "proven_inputs": proven,
        "provisional_inputs": below,
    }


def build_snapshot(
    *,
    repo_root: Path,
    dimensions: Dimensions,
    vehicles: list[dict],
    vehicle_meta: dict | None = None,
    vehicle_error: str | None = None,
    levers: Levers | None = None,
    prompt: str = "",
    products: list[Product] | None = None,
) -> dict:
    levers = clamp_levers(levers or Levers())
    products = products if products is not None else resolve_products(repo_root)
    catalog = _by_id(products)
    inputs = [catalog[product_id] for product_id in (
        "detroit.transit.enriched.vehicle_positions",
        "detroit.portal.schools",
        "detroit.portal.bus_stops",
        "detroit.portal.parcels",
    )]
    card_status = composite_claim_status(inputs)
    schools, notes = filter_schools(dimensions.schools, prompt)
    if vehicle_error:
        notes.append(f"Vehicle feed unavailable ({vehicle_error}). Vehicle counts are 0.")

    radius = levers.radius_m
    clusters: list[dict] = []
    for school in schools:
        counts = dimensions.stats.get(school["id"], {}).get(radius)
        if counts is None:
            counts = dimensions.grid.summarize(school["lat"], school["lon"], radius)
        vehicle_count, vehicle_examples = _vehicles_near(school, vehicles, radius)
        score, term, breakdown = opportunity_score(
            land_bank_count=counts["land_bank_count"],
            vacant_count=counts["vacant_count"],
            stop_count=counts["stop_count"],
            vehicle_count=vehicle_count,
            levers=levers,
        )
        enriched = catalog["detroit.transit.enriched.vehicle_positions"]
        schools_product = catalog["detroit.portal.schools"]
        stops_product = catalog["detroit.portal.bus_stops"]
        parcels_product = catalog["detroit.portal.parcels"]
        evidence = [
            _evidence(
                schools_product,
                f"{school['name']}, {school['address']}, ZIP {school['zip_code']}, status {school['status'] or 'unknown'}.",
                [school["id"]],
            ),
            _evidence(
                stops_product,
                f"{counts['stop_count']} portal bus stops within {radius} m.",
                counts["stop_examples"],
            ),
            _evidence(
                parcels_product,
                (
                    f"{counts['land_bank_count']} land-bank parcels and "
                    f"{counts['vacant_count']} other vacant parcels within {radius} m."
                ),
                counts["land_bank_examples"],
            ),
            _evidence(
                enriched,
                f"{vehicle_count} enriched vehicle positions within {radius} m.",
                vehicle_examples,
            ),
        ]
        clusters.append(
            {
                "id": school["id"],
                "name": school["name"],
                "address": school["address"],
                "zip_code": school["zip_code"],
                "lat": school["lat"],
                "lon": school["lon"],
                "score": score,
                "claim_status": card_status,
                "maturity": catalog["detroit.opportunity.scan"].maturity,
                "score_breakdown": breakdown,
                "components": {
                    "radius_m": radius,
                    "land_bank_count": counts["land_bank_count"],
                    "vacant_count": counts["vacant_count"],
                    "stop_count": counts["stop_count"],
                    "vehicle_count": vehicle_count,
                    "transit_term": term,
                    "transit_mode": levers.transit_mode,
                },
                "evidence": evidence,
            }
        )

    clusters.sort(key=lambda row: (-row["score"], row["name"]))
    for index, row in enumerate(clusters, start=1):
        row["rank"] = index

    parcel_pins: list[dict] = []
    seen_pins: set[str] = set()
    for row in clusters[:PIN_SCHOOLS]:
        for pin in dimensions.grid.sample(
            row["lat"],
            row["lon"],
            radius,
            kind_mask=LAND_BANK,
            limit=PINS_PER_SCHOOL,
        ):
            if pin["label"] in seen_pins:
                continue
            seen_pins.add(pin["label"])
            parcel_pins.append(
                {
                    "parcel_number": pin["label"],
                    "lat": pin["lat"],
                    "lon": pin["lon"],
                    "claim_status": catalog["detroit.portal.parcels"].claim_status,
                }
            )

    warnings = []
    if card_status != "proven":
        warnings.append(
            {
                "code": "below_m3",
                "message": (
                    "Ranked opportunities are provisional. "
                    "At least one input product is below M3."
                ),
            }
        )
    if vehicle_error:
        warnings.append({"code": "vehicles_unavailable", "message": vehicle_error})

    vehicle_rows = []
    enriched_status = catalog["detroit.transit.enriched.vehicle_positions"].claim_status
    for vehicle in vehicles:
        vehicle_rows.append(
            {
                **vehicle,
                "claim_status": enriched_status,
                "product_id": "detroit.transit.enriched.vehicle_positions",
            }
        )

    kafka_topic_read = (vehicle_meta or {}).get("kafka_topic_read") is True
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt": (prompt or "").strip(),
        "prompt_notes": notes,
        "screen_label": screen_label(vehicle_meta, len(vehicles)),
        "trust": _trust(products),
        "scoring": scoring_document(levers),
        "products": [product.to_dict() for product in products],
        "lineage": {
            "nodes": [product.to_dict() for product in products],
            "edges": [
                {"from": src, "to": dst, "label": label} for src, dst, label in LINEAGE_EDGES
            ],
        },
        "sources": {
            **dimensions.sources,
            "vehicles": {
                **(vehicle_meta or {}),
                "error": vehicle_error,
                "count": len(vehicles),
                "origin": "kafka_topic" if kafka_topic_read else "public_gtfsrt",
                "kafka_topic_read": kafka_topic_read,
                "join": "route_id and stop_id to data/dimensions/gtfs_routes.json and gtfs_stops.json",
                "flink_sql": "flink/sql/03_enrich_vehicle_positions.sql",
            },
        },
        "warnings": warnings,
        "feed_limit": FEED_LIMIT,
        "clusters": clusters,
        "map": {
            "bounds": {"min_lon": -83.287, "max_lon": -82.91, "min_lat": 42.255, "max_lat": 42.46},
            "vehicles": vehicle_rows,
            "stops": [
                {
                    "id": stop["id"],
                    "name": stop["name"],
                    "lat": stop["lat"],
                    "lon": stop["lon"],
                    "claim_status": catalog["detroit.portal.bus_stops"].claim_status,
                }
                for stop in dimensions.stops
            ],
            "parcel_pins": parcel_pins,
            "parcel_pins_note": (
                f"Sample of land-bank parcels near the top {PIN_SCHOOLS} clusters "
                f"(up to {PINS_PER_SCHOOL} each). Counts on the cards are the full totals."
            ),
        },
    }
