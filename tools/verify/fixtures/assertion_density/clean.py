"""Clean producer-style module: two asserts, bounded external data, specific errors."""

MAX_RECORDS = 100


class FeedContractError(ValueError):
    """Raised when an external record breaks the publish contract."""


def publish(records: list[dict]) -> int:
    assert isinstance(records, list), "records must be a list"
    count = 0
    assert len(records) <= MAX_RECORDS, "record batch exceeds the publish bound"
    for record in records:
        assert isinstance(record, dict), "each record must be a mapping"
        if "id" not in record:
            raise FeedContractError("record missing id")
        count += 1
    assert count <= MAX_RECORDS, "emitted count exceeded the publish bound"
    return count


def retry_budget(attempts: int) -> int:
    assert isinstance(attempts, int), "attempts must be an int"
    assert 0 <= attempts <= MAX_RECORDS, "attempts exceed the retry cap"
    used = 0
    for _ in range(MAX_RECORDS):
        if used >= attempts:
            break
        used += 1
    assert used <= MAX_RECORDS, "retry loop exceeded its cap"
    return used


def format_topic(topic: str) -> str:
    # assertion-waiver: pure rename of an already validated topic; no new invariant
    return topic.replace("/", "_")


def signal_names() -> list[str]:
    names: list[str] = []
    for name in ("SIGINT", "SIGTERM"):
        assert isinstance(name, str), "signal name must be a string"
        names.append(name)
    assert len(names) == 2, "signal pair must stay a fixed pair"
    return names
