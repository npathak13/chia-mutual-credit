import json

from chia_rs import AugSchemeMPL

from mutual_credit.policy import AccountStats, attested, fixed
from mutual_credit.records import Record, RecordStore, attestations_for, verify_record

K = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
hexpk = lambda sk: bytes(sk.get_g1()).hex()
alice, bob, carol, mallory = K(1), K(2), K(3), K(9)
KNOWN = {hexpk(alice), hexpk(bob), hexpk(carol)}          # enrolled members' keys (from chain)


def agreement(provider, requester):
    r = Record("agreement", {"provider": hexpk(provider), "requester": hexpk(requester), "terms": "garden help, 2h", "price": 30})
    return r.sign("provider", provider).sign("requester", requester)


def test_records_are_self_authenticating():
    ag = agreement(alice, bob)
    assert verify_record(ag, KNOWN) == []
    # a store writer cannot forge: changing the terms breaks both signatures
    forged = Record("agreement", dict(ag.body, price=3000), ag.sigs)
    assert any("invalid" in p for p in verify_record(forged, KNOWN))
    # a missing counterparty signature, an impostor, and a non-member are all flagged
    half = Record("agreement", ag.body, {"provider": ag.sigs["provider"]})
    assert "missing requester signature" in verify_record(half, KNOWN)
    stolen = Record("agreement", ag.body, {"provider": ag.sigs["provider"], "requester": ag.sigs["provider"]})
    assert any("invalid requester" in p for p in verify_record(stolen, KNOWN))
    outsider = agreement(alice, mallory)
    assert any("not a known member" in p for p in verify_record(outsider, KNOWN))


def test_store_root_and_inclusion_proofs():
    store = RecordStore()
    recs = [agreement(alice, bob), agreement(bob, carol), Record("offering", {"provider": hexpk(alice), "what": "tutoring"}).sign("provider", alice)]
    for r in recs:
        store.put(r)
    root = store.root()
    for r in recs:
        assert RecordStore.verify(r.key, store.kv[r.key], store.prove(r.key), root)
    # a tampered value does not verify against the committed root
    assert not RecordStore.verify(recs[0].key, store.kv[recs[0].key].replace("30", "31"), store.prove(recs[0].key), root)
    store.put(agreement(alice, carol))
    assert store.root() != root                          # the root commits to the whole store


def test_attestations_feed_the_limit_policy_only_when_verified_and_counterparty_signed():
    store = RecordStore()
    ag = agreement(alice, bob)                           # alice provides, bob receives
    store.put(ag)
    ful = Record("fulfilment", {"agreement": ag.id, "requester": hexpk(bob), "note": "delivered"}).sign("requester", bob)
    store.put(ful)
    trusted = {hexpk(bob)}
    got = attestations_for(hexpk(alice), store, KNOWN, trusted)
    assert [(a.kind, a.weight_ok) for a in got] == [("fulfilled", True)]
    # alice cannot vouch for herself: a fulfilment signed by the PROVIDER is not accepted as an attestation about her
    selfie = Record("fulfilment", {"agreement": ag.id, "requester": hexpk(alice)}).sign("requester", alice)
    store.put(selfie)
    recs = {k: Record.from_json(v) for k, v in store.kv.items()}
    assert "fulfilment must be signed by the agreement's requester" in verify_record(selfie, KNOWN, recs)
    assert len(attestations_for(hexpk(alice), store, KNOWN, trusted)) == 1
    # an issuer the operator does not trust is recorded but carries no weight
    assert attestations_for(hexpk(alice), store, KNOWN, set())[0].weight_ok is False
    # a stranger cannot dispute an agreement they are not party to
    out = Record("dispute", {"agreement": ag.id, "complainant": hexpk(carol)}).sign("complainant", carol)
    assert any("not a party" in p for p in verify_record(out, KNOWN, {r.key: r for r in map(Record.from_json, store.kv.values())} | {out.key: out}))
    # and the policy consumes them with bounded effect
    pol = attested(fixed(-100, 100), bonus=20, penalty=40, max_adjust=60)
    floor, ceil = pol(AccountStats(0, attestations=tuple(got)), 10 ** 6)
    assert (floor, ceil) == (-120, 100)


def test_dispute_by_a_party_counts_against_the_counterparty():
    store = RecordStore()
    ag = agreement(alice, bob)
    store.put(ag)
    store.put(Record("dispute", {"agreement": ag.id, "complainant": hexpk(bob), "reason": "not delivered"}).sign("complainant", bob))
    got = attestations_for(hexpk(alice), store, KNOWN, {hexpk(bob)})
    assert [a.kind for a in got] == ["disputed"]
    assert attestations_for(hexpk(bob), store, KNOWN, {hexpk(bob)}) == []   # it says nothing about the complainant
