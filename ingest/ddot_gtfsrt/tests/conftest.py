from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def vehicles_pb() -> bytes:
    return (FIXTURES / "vehicles.sample.pb").read_bytes()


@pytest.fixture
def trips_pb() -> bytes:
    return (FIXTURES / "trips.sample.pb").read_bytes()


@pytest.fixture
def alerts_pb() -> bytes:
    return (FIXTURES / "alerts.sample.pb").read_bytes()
