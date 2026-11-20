from datetime import UTC, datetime


def utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    return value.astimezone(UTC)


def epoch(value: datetime) -> float:
    return utc(value).timestamp()


def available_at(published_at: datetime | None, first_seen_at: datetime) -> float:
    seen = epoch(first_seen_at)
    return max(seen, epoch(published_at)) if published_at else seen
