"""Behavior tests for maturity labels, scores, and the scan snapshot."""

from __future__ import annotations

import unittest
from pathlib import Path

from ui.scan.dimensions import Dimensions, precompute
from ui.scan.gtfsrt import decode_vehicle_feed, enrich_vehicles
from ui.scan.maturity import (
    INPUT_IDS,
    claim_status,
    composite_claim_status,
    odps_maturity_by_product_key,
    resolve_products,
)
from ui.scan.score import Levers, clamp_levers, opportunity_score, transit_term
from ui.scan.snapshot import NOT_KAFKA_LABEL, build_snapshot, filter_schools, screen_label
from ui.scan.spatial import LAND_BANK, Grid, haversine_m

REPO = Path(__file__).resolve().parents[2]
FIXTURE = (
    REPO
    / "ingest"
    / "ddot_gtfsrt"
    / "tests"
    / "fixtures"
    / "vehicles.sample.pb"
)


def _dimensions() -> Dimensions:
    schools = [
        {
            "id": "a",
            "name": "Alpha Elementary",
            "address": "1 Main St",
            "zip_code": "48201",
            "lat": 42.35,
            "lon": -83.10,
            "status": "Open-Active",
        },
        {
            "id": "b",
            "name": "Beta High",
            "address": "9 Oak Ave",
            "zip_code": "48202",
            "lat": 42.40,
            "lon": -83.20,
            "status": "Open-Active",
        },
    ]
    grid = Grid()
    grid.add(42.35, -83.10, 0, "stop-a")
    for index in range(6):
        grid.add(42.40 + index * 0.0001, -83.20, 0, f"stop-b{index}")
    for index in range(5):
        grid.add(42.35, -83.10, LAND_BANK, f"lb-{index}")
    # About 334 m north of Alpha: inside 400 m, outside 250 m.
    grid.add(42.353, -83.10, LAND_BANK, "lb-far")
    return Dimensions(
        schools=schools,
        stops=[{"id": "stop-a", "name": "Main", "lat": 42.35, "lon": -83.10, "route_number": "1"}],
        routes_by_id={"27": {"route_short_name": "27", "route_long_name": "Test Route", "route_color": "004851"}},
        gtfs_stops_by_id={"10": {"stop_name": "Warren & Ann Arbor Tr"}},
        grid=grid,
        stats=precompute(schools, grid),
        sources={"schools": {"retrieved_at": "2026-12-12T00:00:00Z", "path": "fixture"}},
    )


def _vehicles() -> list[dict]:
    return [
        {
            "vehicle_id": "2231",
            "lat": 42.35,
            "lon": -83.10,
            "route_id": "27",
            "route_short_name": "27",
            "route_long_name": "Test Route",
            "route_color": "004851",
            "stop_id": "10",
            "stop_name": "Warren & Ann Arbor Tr",
            "speed_mps": 5.0,
            "bearing": 90.0,
            "timestamp": 1,
        }
    ]


class PageTests(unittest.TestCase):
    def test_one_screen_has_the_scan_regions(self):
        html = (REPO / "ui" / "index.html").read_text(encoding="utf-8")
        for needle in (
            'id="prompt-form"',
            'id="map-svg"',
            'id="board-body"',
            'id="feed-list"',
            'id="lever-form"',
            'id="lineage-panel"',
        ):
            self.assertIn(needle, html)
        self.assertNotIn("MOCK DATA", html)


class MaturityTests(unittest.TestCase):
    def test_only_m3_and_m4_are_proven(self):
        for level in ("", "M0", "M1", "M2", "M9", "draft"):
            self.assertEqual(claim_status(level), "provisional", level)
        self.assertEqual(claim_status("M3"), "proven")
        self.assertEqual(claim_status("m4"), "proven")

    def test_composite_requires_every_input(self):
        products = resolve_products(REPO, overrides={"detroit.portal.parcels": "M3"})
        inputs = [product for product in products if product.role == "input"]
        self.assertEqual(composite_claim_status(inputs), "provisional")
        products = resolve_products(REPO, overrides={product_id: "M4" for product_id in INPUT_IDS})
        inputs = [product for product in products if product.role == "input"]
        self.assertEqual(composite_claim_status(inputs), "proven")

    def test_repo_catalog_follows_odps_files(self):
        claimed = odps_maturity_by_product_key(REPO)
        self.assertEqual(claimed.get("mesh.telemetry"), "M2")
        products = resolve_products(REPO)
        for product in products:
            if product.product_id in claimed:
                self.assertEqual(product.maturity, claimed[product.product_id])
            else:
                self.assertEqual(product.maturity, "M0")
            self.assertEqual(product.claim_status, claim_status(product.maturity))
        inputs = [product for product in products if product.role == "input"]
        self.assertTrue(inputs)
        self.assertTrue(all(product.claim_status == "provisional" for product in inputs))


class ScoreTests(unittest.TestCase):
    def test_served_and_gap_terms(self):
        self.assertEqual(transit_term(2, 1, "served"), 5)
        self.assertAlmostEqual(transit_term(6, 0, "gap"), 20 / 7)

    def test_invalid_radius_snaps_to_400(self):
        clamped = clamp_levers(Levers(radius_m=100, transit_mode="nope", land_bank_weight=9))
        self.assertEqual(clamped.radius_m, 400)
        self.assertEqual(clamped.transit_mode, "served")
        self.assertEqual(clamped.land_bank_weight, 5.0)

    def test_haversine_one_thousandth_degree_lat(self):
        distance = haversine_m(42.35, -83.1, 42.351, -83.1)
        self.assertGreater(distance, 100)
        self.assertLess(distance, 120)


class SnapshotTests(unittest.TestCase):
    def test_rank_uses_live_counts_and_formula(self):
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            levers=Levers(),
        )
        self.assertEqual(snap["trust"]["claim_status"], "provisional")
        self.assertEqual(snap["clusters"][0]["id"], "a")
        top = snap["clusters"][0]
        self.assertEqual(top["components"]["land_bank_count"], 6)
        self.assertEqual(top["components"]["stop_count"], 1)
        self.assertEqual(top["components"]["vehicle_count"], 1)
        self.assertEqual(top["claim_status"], "provisional")
        expected, _, breakdown = opportunity_score(
            land_bank_count=6,
            vacant_count=0,
            stop_count=1,
            vehicle_count=1,
            levers=Levers(),
        )
        self.assertEqual(top["score"], expected)
        self.assertEqual(top["score_breakdown"], breakdown)
        self.assertTrue(all(item["claim_status"] == "provisional" for item in top["evidence"]))
        self.assertIn("below_m3", {item["code"] for item in snap["warnings"]})

    def test_shorter_radius_drops_the_far_parcel(self):
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=[],
            levers=Levers(radius_m=250),
        )
        alpha = next(row for row in snap["clusters"] if row["id"] == "a")
        self.assertEqual(alpha["components"]["land_bank_count"], 5)
        self.assertEqual(alpha["components"]["vehicle_count"], 0)

    def test_partial_m3_keeps_the_card_provisional(self):
        products = resolve_products(REPO, overrides={"detroit.portal.parcels": "M3"})
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            products=products,
        )
        card = snap["clusters"][0]
        self.assertEqual(card["claim_status"], "provisional")
        by_product = {item["product_id"]: item["claim_status"] for item in card["evidence"]}
        self.assertEqual(by_product["detroit.portal.parcels"], "proven")
        self.assertEqual(by_product["detroit.portal.schools"], "provisional")
        self.assertEqual(by_product["detroit.transit.enriched.vehicle_positions"], "provisional")

    def test_all_inputs_m3_marks_the_card_proven(self):
        products = resolve_products(REPO, overrides={product_id: "M3" for product_id in INPUT_IDS})
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            products=products,
        )
        self.assertEqual(snap["trust"]["headline"], "Proven")
        self.assertEqual(snap["clusters"][0]["claim_status"], "proven")
        self.assertTrue(all(item["claim_status"] == "proven" for item in snap["clusters"][0]["evidence"]))
        self.assertNotIn("below_m3", {item["code"] for item in snap["warnings"]})

    def test_composite_self_claim_does_not_promote_cards(self):
        products = resolve_products(REPO, overrides={"detroit.opportunity.scan": "M4"})
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            products=products,
        )
        self.assertEqual(snap["clusters"][0]["maturity"], "M4")
        self.assertEqual(snap["clusters"][0]["claim_status"], "provisional")

    def test_prompt_filters_a_school_name(self):
        matched, notes = filter_schools(_dimensions().schools, "Alpha")
        self.assertEqual([school["id"] for school in matched], ["a"])
        self.assertTrue(any("Filtered" in note for note in notes))

    def test_prompt_without_a_place_stays_citywide(self):
        matched, notes = filter_schools(
            _dimensions().schools,
            "Where should Detroit invest before next week",
        )
        self.assertEqual(len(matched), 2)
        self.assertTrue(any("citywide" in note for note in notes))

    def test_default_screen_does_not_claim_the_kafka_topic(self):
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            vehicle_meta={"url": "https://www.myddotbus.com/gtfsrt/vehicles", "fetched_at": "2026-12-13T00:00:00Z"},
        )
        self.assertEqual(snap["screen_label"], NOT_KAFKA_LABEL)
        self.assertIn("Not the Kafka topic detroit.transit.enriched.vehicle_positions", snap["screen_label"])
        self.assertEqual(snap["sources"]["vehicles"]["origin"], "public_gtfsrt")
        self.assertIs(snap["sources"]["vehicles"]["kafka_topic_read"], False)

    def test_kafka_flag_changes_the_screen_label(self):
        label = screen_label(
            {"kafka_topic_read": True, "topic": "detroit.transit.enriched.vehicle_positions", "fetched_at": "2026-12-13T00:00:00Z"},
            4,
        )
        self.assertIn("Kafka topic detroit.transit.enriched.vehicle_positions", label)
        self.assertNotIn("Not the Kafka topic", label)
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=_vehicles(),
            vehicle_meta={"kafka_topic_read": True, "fetched_at": "2026-12-13T00:00:00Z"},
        )
        self.assertEqual(snap["sources"]["vehicles"]["origin"], "kafka_topic")
        self.assertIs(snap["sources"]["vehicles"]["kafka_topic_read"], True)

    def test_vehicle_error_zeros_the_count(self):
        snap = build_snapshot(
            repo_root=REPO,
            dimensions=_dimensions(),
            vehicles=[],
            vehicle_error="URLError: timed out",
        )
        self.assertEqual(snap["clusters"][0]["components"]["vehicle_count"], 0)
        self.assertIn("vehicles_unavailable", {item["code"] for item in snap["warnings"]})

    def test_sample_feed_decodes_positions(self):
        records, meta = decode_vehicle_feed(FIXTURE.read_bytes())
        self.assertGreater(meta["entity_count"], 0)
        self.assertGreater(len(records), 0)
        self.assertIsInstance(records[0]["lat"], float)
        self.assertIsInstance(records[0]["lon"], float)
        enriched = enrich_vehicles(
            [{"vehicle_id": "9", "lat": 42.33, "lon": -83.05, "route_id": "27", "stop_id": "10", "speed_mps": 1, "bearing": 0, "timestamp": 1}],
            _dimensions().routes_by_id,
            _dimensions().gtfs_stops_by_id,
        )
        self.assertEqual(enriched[0]["route_short_name"], "27")
        self.assertEqual(enriched[0]["stop_name"], "Warren & Ann Arbor Tr")


if __name__ == "__main__":
    unittest.main()
