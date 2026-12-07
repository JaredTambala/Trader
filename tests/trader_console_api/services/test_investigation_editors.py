"""Exercise investigation mounts on the local filesystem.

Subject: Editor assignment. Level: Service integration.
Collaborators: Real directories and concurrent host claims.
Guarantees: Isolation, retry, read-only lookup and durable exhaustion.
Non-goals: Docker lifecycle, browser authentication and SQL transactions.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest

from trader_console_api.investigation_editors import InvestigationEditors, editor_key


def test_concurrent_claims_survive_reopening(tmp_path):
    """Retries share a slot and competing conversations cannot acquire the same mount."""
    keys = ("slot_a", "slot_b")
    for key in keys:
        (tmp_path / key).mkdir()
    pool = InvestigationEditors("jared", "scope", tmp_path, keys)
    assert not pool.resolve("jared", "conversation_one")
    assert not pool.resolve("other", "conversation_one", reserve=True)
    assert not editor_key("slot_a", "jared", keys, pool, reserve=True)
    ids = ("conversation_one", "conversation_two") * 4
    with ThreadPoolExecutor(4) as workers:
        claims = list(workers.map(lambda identity: pool.resolve("jared", identity, reserve=True), ids))
    assert set(claims) == set(keys)
    assert claims == claims[:2] * 4
    assert replace(pool).resolve("jared", ids[0]) == claims[0]
    assert not replace(pool, scope="elsewhere").resolve("jared", ids[0], reserve=True)
    assert not pool.resolve("jared", "conversation_extra", reserve=True)
    assert not pool.resolve("other", ids[0])


def test_nonempty_and_redirected_mounts_are_not_claimed(tmp_path):
    """A missing binding never authorises reusing previous work or following a symlink."""
    mount = tmp_path / "slot_a"
    mount.mkdir()
    (mount / "previous").touch()
    pool = InvestigationEditors("jared", "scope", tmp_path, ("slot_a",))
    assert not pool.resolve("jared", "conversation_new", reserve=True)
    (mount / ".investigation.json").symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="mount"):
        pool.resolve("jared", "conversation_new", reserve=True)
