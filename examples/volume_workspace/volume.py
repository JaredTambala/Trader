"""Observable daily share-volume change for the local workspace demonstration."""


def volume_change(volumes: tuple[int, ...], session: int) -> float:
    """Return fractional change from the preceding completed session."""
    if not 0 < session < len(volumes):
        raise ValueError("two observed sessions are required")
    previous, current = volumes[session - 1], volumes[session]
    if previous <= 0 or current < 0:
        raise ValueError("volume requires a positive baseline and non-negative observation")
    return (current - previous) / previous
