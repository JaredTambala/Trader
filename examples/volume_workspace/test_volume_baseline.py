"""A synthetic volume baseline case saved during live editor inspection."""

from volume import volume_change


def test_unchanged_share_volume():
    """Equal adjacent observations have zero fractional change."""
    assert volume_change((100, 100), session=1) == 0.0
