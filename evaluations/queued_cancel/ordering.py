"""Shared validation and causal ordering for synthetic event streams."""


def exact_integer(value):
    return type(value) is int and value >= 0


def event_before(first, second):
    """Return strict order for validated events; equal positions are ambiguous."""
    return (first["tick"], first["order"]) < (second["tick"], second["order"])


def deduplicated_streams(trace):
    streams = {}
    for source in ("bank", "provider", "ledger"):
        seen = {}
        for event in trace["streams"][source]:
            if event.get("instruction_id") != "I" or event.get("attempt_id") not in ("A", "B"):
                raise ValueError("unknown instruction or attempt")
            if not exact_integer(event.get("tick")) or not exact_integer(event.get("order")):
                raise ValueError("invalid event tick or order")
            event_id = event.get("event_id")
            if not isinstance(event_id, str) or not event_id:
                raise ValueError("invalid event ID")
            if event_id in seen and seen[event_id] != event:
                raise ValueError("conflicting duplicate event")
            seen[event_id] = event
        streams[source] = list(seen.values())
    return streams
