"""Audit-friendly identifier helpers."""

from uuid import uuid4


def new_correlation_id() -> str:
    """Create a UUID used to correlate events across module boundaries."""
    return str(uuid4())
