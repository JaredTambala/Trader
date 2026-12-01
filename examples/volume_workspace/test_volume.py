"""Synthetic observations for inspecting an authoring test in the editor."""

from volume import volume_change


def test_future_volume_cannot_change_tuesday():
    """Tuesday's observable volume change is independent of Wednesday's volume."""
    monday, tuesday = 100, 150
    for wednesday in (0, 900):
        assert volume_change((monday, tuesday, wednesday), session=1) == 0.5


def test_falling_volume_uses_previous_session_as_baseline():
    """A fall from 200 shares to 150 is a 25% decline from the prior session."""
    assert volume_change((200, 150), session=1) == -0.25
