"""Behavior of the route-stop cell key shared with the Flink enrichment SQL."""

from __future__ import annotations

from pathlib import Path

from route_stop_cells import (
    SCALE,
    StopPoint,
    build_cells,
    cell_index,
    cell_key,
    lookup_cell,
    nearest_stop,
    stops_by_route,
)

SQL = Path(__file__).resolve().parents[2] / "flink" / "sql" / "03_enrich_vehicle_positions.sql"


def test_cell_index_matches_half_away_from_zero():
    # Positive and negative halves. Flink ROUND on a live coordinate matched
    # this function (42.37041091918945 * 1000 would be the same rule at SCALE).
    assert cell_index(1.5, scale=1) == 2
    assert cell_index(-1.5, scale=1) == -2
    assert cell_index(42.37041091918945, scale=4000) == 169482
    assert cell_index(-83.11781311035156, scale=4000) == -332471


def test_sql_uses_the_same_scale():
    text = SQL.read_text(encoding="utf-8")
    assert f"latitude` * {SCALE}" in text
    assert f"longitude` * {SCALE}" in text


def test_nearest_stop_on_route_ignores_a_closer_stop_on_another_route():
    grouped = {
        "10": [StopPoint("a", "A", 42.0, -83.0), StopPoint("b", "B", 42.01, -83.0)],
        "12": [StopPoint("c", "C", 42.0001, -83.0)],
    }
    found = nearest_stop("10", 42.0001, -83.0, grouped)
    assert found is not None
    assert found.stop_id == "a"


def test_cell_lookup_returns_the_stop_nearest_the_cell_center():
    grouped = {
        "10": [StopPoint("a", "A", 42.0, -83.0), StopPoint("b", "B", 42.02, -83.0)],
    }
    cells = build_cells(grouped, scale=SCALE, radius=2)
    vehicle_lat = 42.0002
    vehicle_lon = -83.0001
    found = lookup_cell(cells, "10", vehicle_lat, vehicle_lon)
    exact = nearest_stop("10", vehicle_lat, vehicle_lon, grouped)
    assert found is not None and exact is not None
    assert found.stop_id == exact.stop_id == "a"
    assert found.key == cell_key("10", vehicle_lat, vehicle_lon)


def test_stops_by_route_uses_trips_and_stop_times():
    grouped = stops_by_route(
        trips=[{"trip_id": "t1", "route_id": "10"}, {"trip_id": "t2", "route_id": "12"}],
        stop_times=[
            {"trip_id": "t1", "stop_id": "a"},
            {"trip_id": "t1", "stop_id": "a"},
            {"trip_id": "t2", "stop_id": "b"},
        ],
        stops=[
            {"stop_id": "a", "stop_name": "A", "stop_lat": "42.0", "stop_lon": "-83.0"},
            {"stop_id": "b", "stop_name": "B", "stop_lat": "42.1", "stop_lon": "-83.1"},
        ],
    )
    assert set(grouped) == {"10", "12"}
    assert [stop.stop_id for stop in grouped["10"]] == ["a"]
