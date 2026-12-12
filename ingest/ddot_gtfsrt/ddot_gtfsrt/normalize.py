"""Normalize GTFS-RT entities into JSON records for Detroit transit topics."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterator

from google.protobuf.json_format import MessageToDict
from google.transit import gtfs_realtime_pb2

from .decode import DecodedFeed
from .topics import AGENCY_ID, FEED_TO_TOPIC


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _enum_name(message: Any, field: str, value: int) -> str | None:
    try:
        return message.DESCRIPTOR.fields_by_name[field].enum_type.values_by_number[value].name
    except Exception:
        return None if value == 0 else str(value)


def _translated_text(field: Any) -> dict[str, Any] | None:
    if field is None:
        return None
    translations = []
    for t in field.translation:
        translations.append(
            {
                "text": t.text,
                "language": t.language or None,
            }
        )
    if not translations:
        return None
    return {"translation": translations}


def _trip_descriptor(trip: gtfs_realtime_pb2.TripDescriptor) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if trip.trip_id:
        out["trip_id"] = trip.trip_id
    if trip.route_id:
        out["route_id"] = trip.route_id
    if trip.direction_id:
        out["direction_id"] = int(trip.direction_id)
    if trip.start_time:
        out["start_time"] = trip.start_time
    if trip.start_date:
        out["start_date"] = trip.start_date
    # Proto3 scalars: include schedule_relationship whenever a name resolves
    rel = _enum_name(trip, "schedule_relationship", trip.schedule_relationship)
    if rel is not None:
        out["schedule_relationship"] = rel
    return out


def _vehicle_descriptor(vehicle: gtfs_realtime_pb2.VehicleDescriptor) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if vehicle.id:
        out["id"] = vehicle.id
    if vehicle.label:
        out["label"] = vehicle.label
    if vehicle.license_plate:
        out["license_plate"] = vehicle.license_plate
    return out


def _position(pos: gtfs_realtime_pb2.Position) -> dict[str, Any]:
    out: dict[str, Any] = {
        "latitude": float(pos.latitude),
        "longitude": float(pos.longitude),
    }
    if pos.HasField("bearing"):
        out["bearing"] = float(pos.bearing)
    if pos.HasField("odometer"):
        out["odometer"] = float(pos.odometer)
    if pos.HasField("speed"):
        out["speed"] = float(pos.speed)
    return out


def normalize_vehicle_position(
    entity: gtfs_realtime_pb2.FeedEntity,
    *,
    feed_timestamp: int,
    ingest_ts: str,
) -> dict[str, Any]:
    vp = entity.vehicle
    record: dict[str, Any] = {
        "entity_id": entity.id,
        "agency_id": AGENCY_ID,
        "is_deleted": bool(entity.is_deleted),
        "feed_timestamp": feed_timestamp,
        "ingest_ts": ingest_ts,
    }
    if vp.HasField("trip"):
        record["trip"] = _trip_descriptor(vp.trip)
        if vp.trip.trip_id:
            record["trip_id"] = vp.trip.trip_id
        if vp.trip.route_id:
            record["route_id"] = vp.trip.route_id
    if vp.HasField("vehicle"):
        record["vehicle"] = _vehicle_descriptor(vp.vehicle)
        if vp.vehicle.id:
            record["vehicle_id"] = vp.vehicle.id
    if vp.HasField("position"):
        record["position"] = _position(vp.position)
        record["latitude"] = float(vp.position.latitude)
        record["longitude"] = float(vp.position.longitude)
        if vp.position.HasField("bearing"):
            record["bearing"] = float(vp.position.bearing)
        if vp.position.HasField("speed"):
            record["speed"] = float(vp.position.speed)
    if vp.HasField("timestamp"):
        record["timestamp"] = int(vp.timestamp)
    if vp.HasField("current_stop_sequence"):
        record["current_stop_sequence"] = int(vp.current_stop_sequence)
    if vp.stop_id:
        record["stop_id"] = vp.stop_id
    if vp.HasField("current_status"):
        record["current_status"] = _enum_name(vp, "current_status", vp.current_status)
    if vp.HasField("congestion_level"):
        record["congestion_level"] = _enum_name(vp, "congestion_level", vp.congestion_level)
    if vp.HasField("occupancy_status"):
        record["occupancy_status"] = _enum_name(vp, "occupancy_status", vp.occupancy_status)
    return record


def normalize_trip_update(
    entity: gtfs_realtime_pb2.FeedEntity,
    *,
    feed_timestamp: int,
    ingest_ts: str,
) -> dict[str, Any]:
    tu = entity.trip_update
    record: dict[str, Any] = {
        "entity_id": entity.id,
        "agency_id": AGENCY_ID,
        "is_deleted": bool(entity.is_deleted),
        "feed_timestamp": feed_timestamp,
        "ingest_ts": ingest_ts,
        "trip": _trip_descriptor(tu.trip) if tu.HasField("trip") else {},
        "stop_time_update": [],
    }
    if tu.HasField("trip"):
        if tu.trip.trip_id:
            record["trip_id"] = tu.trip.trip_id
        if tu.trip.route_id:
            record["route_id"] = tu.trip.route_id
    if tu.HasField("vehicle"):
        record["vehicle"] = _vehicle_descriptor(tu.vehicle)
        if tu.vehicle.id:
            record["vehicle_id"] = tu.vehicle.id
    if tu.HasField("timestamp"):
        record["timestamp"] = int(tu.timestamp)
    if tu.HasField("delay"):
        record["delay"] = int(tu.delay)

    for stu in tu.stop_time_update:
        item: dict[str, Any] = {}
        if stu.HasField("stop_sequence"):
            item["stop_sequence"] = int(stu.stop_sequence)
        if stu.stop_id:
            item["stop_id"] = stu.stop_id
        if stu.HasField("arrival"):
            arrival: dict[str, Any] = {}
            if stu.arrival.HasField("delay"):
                arrival["delay"] = int(stu.arrival.delay)
            if stu.arrival.HasField("time"):
                arrival["time"] = int(stu.arrival.time)
            if stu.arrival.HasField("uncertainty"):
                arrival["uncertainty"] = int(stu.arrival.uncertainty)
            item["arrival"] = arrival
        if stu.HasField("departure"):
            departure: dict[str, Any] = {}
            if stu.departure.HasField("delay"):
                departure["delay"] = int(stu.departure.delay)
            if stu.departure.HasField("time"):
                departure["time"] = int(stu.departure.time)
            if stu.departure.HasField("uncertainty"):
                departure["uncertainty"] = int(stu.departure.uncertainty)
            item["departure"] = departure
        if stu.HasField("schedule_relationship"):
            item["schedule_relationship"] = _enum_name(
                stu, "schedule_relationship", stu.schedule_relationship
            )
        record["stop_time_update"].append(item)
    return record


def normalize_alert(
    entity: gtfs_realtime_pb2.FeedEntity,
    *,
    feed_timestamp: int,
    ingest_ts: str,
) -> dict[str, Any]:
    alert = entity.alert
    record: dict[str, Any] = {
        "entity_id": entity.id,
        "agency_id": AGENCY_ID,
        "is_deleted": bool(entity.is_deleted),
        "feed_timestamp": feed_timestamp,
        "ingest_ts": ingest_ts,
        "informed_entity": [],
    }
    if alert.HasField("cause"):
        record["cause"] = _enum_name(alert, "cause", alert.cause)
    if alert.HasField("effect"):
        record["effect"] = _enum_name(alert, "effect", alert.effect)
    header = _translated_text(alert.header_text if alert.HasField("header_text") else None)
    if header:
        record["header_text"] = header
        # Convenience: first English (or first) translation
        for t in header["translation"]:
            if t.get("language") in {None, "en"}:
                record["header"] = t["text"]
                break
        else:
            record["header"] = header["translation"][0]["text"]
    description = _translated_text(
        alert.description_text if alert.HasField("description_text") else None
    )
    if description:
        record["description_text"] = description
        for t in description["translation"]:
            if t.get("language") in {None, "en"}:
                record["description"] = t["text"]
                break
        else:
            record["description"] = description["translation"][0]["text"]
    for ie in alert.informed_entity:
        # Prefer MessageToDict for nested selectors; keep snake_case field names
        record["informed_entity"].append(
            MessageToDict(ie, preserving_proto_field_name=True)
        )
    if alert.active_period:
        record["active_period"] = [
            MessageToDict(p, preserving_proto_field_name=True) for p in alert.active_period
        ]
    if alert.url and alert.HasField("url"):
        url = _translated_text(alert.url)
        if url:
            record["url"] = url
    return record


def record_key(topic: str, record: dict[str, Any]) -> str:
    """Kafka message key: prefer stable entity identifiers."""
    for candidate in ("vehicle_id", "trip_id", "entity_id"):
        value = record.get(candidate)
        if value:
            return str(value)
    return record.get("entity_id") or topic


def iter_normalized_records(
    decoded: DecodedFeed,
    *,
    ingest_ts: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield envelope objects ready for sinks: topic, key, record."""
    ingest = ingest_ts or _utc_now_iso()
    topic = FEED_TO_TOPIC[decoded.feed]
    feed_ts = decoded.feed_timestamp

    for entity in decoded.message.entity:
        if entity.HasField("vehicle"):
            payload = normalize_vehicle_position(
                entity, feed_timestamp=feed_ts, ingest_ts=ingest
            )
        elif entity.HasField("trip_update"):
            payload = normalize_trip_update(
                entity, feed_timestamp=feed_ts, ingest_ts=ingest
            )
        elif entity.HasField("alert"):
            payload = normalize_alert(entity, feed_timestamp=feed_ts, ingest_ts=ingest)
        else:
            continue

        yield {
            "topic": topic,
            "feed": decoded.feed,
            "key": record_key(topic, payload),
            "record": payload,
        }
