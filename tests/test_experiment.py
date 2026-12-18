"""Keep the expected failures visible as well as successful recoveries."""

import pytest

from pace.experiment.chain import Chain
from pace.experiment.recovery import RECIPES, Model, Signer, restore
from pace.experiment.trials import run
from wallet.signer import EXAMPLE_WORDS


@pytest.mark.parametrize("model", list(Model))
def test_recovery_matrix(model):
    results = run(model)
    script = model == Model.SCRIPT
    event = model == Model.EVENT
    for layout in ("keys", "numbers"):
        dense = results[f"{layout}_dense"]
        gap = results[f"{layout}_gap"]
        assert dense["active"] == dense["with_factories"] == 2
        assert dense["tag_links_pair"] == (event and layout == "keys")
        assert gap["hints"] == ((2 if layout == "keys" else 1) if event else 0)
        assert gap["active"] == (2 if script else 1)
        assert gap["funded"] == int(script)
        assert gap["followed"] == (2 if script or (event and layout == "keys") else 1)
        assert gap["with_factories"] == 3
    assert results["independent_keys"] == (2 if script else 1)
    assert results["lifecycle"] == {
        "rotation": 2,
        "migration": 2,
        "old_phrase": 1,
        "new_phrase": int(not script),
        "new_with_reverse": 1,
    }
    assert results["hybrid"] == {"member_hits": 0, "hint": event, "group_hits": 1}


def test_copied_discovery_tag_cannot_authorize_or_force_unbounded_scan():
    chain = Chain()
    tag = Signer(EXAMPLE_WORDS, "").tag(0)
    unrelated = bytes.fromhex("ab" * 32)
    address = chain.factory.functions.getAddress(unrelated).call()
    chain.transact(
        chain.registration.functions.deploy(chain.factory.address, unrelated, tag, RECIPES[2])
    )
    recovered = restore([chain], Model.EVENT, EXAMPLE_WORDS, follow_hints=True)
    assert recovered.hints == {(chain.eth.chain_id, address): {RECIPES[2]}}
    assert not recovered.active and not recovered.funded_only
    assert recovered.derived == 2


def test_chain_read_failure_stops_restore(monkeypatch):
    chain = Chain()

    def offline(actor):
        raise ConnectionError("incomplete history")

    monkeypatch.setattr(chain, "history", offline)
    with pytest.raises(ConnectionError, match="incomplete history"):
        restore([chain], Model.COMMON, EXAMPLE_WORDS)
