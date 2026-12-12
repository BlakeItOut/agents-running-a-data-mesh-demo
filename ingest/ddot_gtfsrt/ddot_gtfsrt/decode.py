"""Decode GTFS-Realtime FeedMessage protobuf payloads."""

from __future__ import annotations

from dataclasses import dataclass

from google.transit import gtfs_realtime_pb2


class FeedDecodeError(Exception):
    """Raised when protobuf bytes cannot be parsed as a GTFS-RT FeedMessage."""


@dataclass(frozen=True)
class DecodedFeed:
    feed: str
    message: gtfs_realtime_pb2.FeedMessage

    @property
    def feed_timestamp(self) -> int:
        return int(self.message.header.timestamp)

    @property
    def entity_count(self) -> int:
        return len(self.message.entity)


def decode_feed_message(payload: bytes, *, feed: str) -> DecodedFeed:
    """Parse raw protobuf bytes into a GTFS-RT FeedMessage."""
    if not payload:
        raise FeedDecodeError(f"empty protobuf payload for feed {feed!r}")
    message = gtfs_realtime_pb2.FeedMessage()
    try:
        message.ParseFromString(payload)
    except Exception as exc:  # protobuf raises DecodeError subclasses
        raise FeedDecodeError(f"failed to parse GTFS-RT protobuf for feed {feed!r}: {exc}") from exc
    if not message.header.gtfs_realtime_version and not message.entity:
        # Extremely defensive: empty/uninitialized message
        raise FeedDecodeError(f"parsed message for feed {feed!r} has no header version or entities")
    return DecodedFeed(feed=feed, message=message)
