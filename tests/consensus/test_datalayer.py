"""Economic records published through a real DataLayer store: on-chain root in SpendSim, off-chain tree and proofs from
Chia's DataStore, signatures from our records. A third party verifies everything from public data."""
import asyncio
import pathlib
import tempfile

from chia.data_layer.data_layer_util import Status, leaf_hash
from chia.data_layer.data_store import DataStore
from chia_rs import AugSchemeMPL

from mutual_credit.datalayer import EMPTY_ROOT, OnChainStore, read_roots
from mutual_credit.fixture import environment
from mutual_credit.policy import AccountStats, attested, fixed
from mutual_credit.records import Record, attestations_for, verify_record

K = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
hexpk = lambda sk: bytes(sk.get_g1()).hex()


async def main():
    alice, bob, carol, mallory = K(1), K(2), K(3), K(9)
    known = {hexpk(alice), hexpk(bob), hexpk(carol)}
    async with environment() as env:
        registry_owner = K(50)
        store = await OnChainStore(env, registry_owner).launch()
        sid = store.launcher_id
        assert await read_roots(env.client, sid) == [EMPTY_ROOT]
        print("PASS launched a DataLayer store singleton; third party reads its empty root from chain")

        with tempfile.TemporaryDirectory() as d:
            d = pathlib.Path(d); (d / "m").mkdir(); (d / "k").mkdir()
            async with DataStore.managed(database=d / "dl.sqlite", merkle_blobs_path=d / "m",
                                         key_value_blobs_path=d / "k") as ds:
                await ds.create_tree(sid, status=Status.COMMITTED)

                async def publish(recs):
                    for r in recs:
                        await ds.insert(r.key.encode(), r.to_json().encode(), sid, status=Status.COMMITTED)
                    root = (await ds.get_tree_root(sid)).node_hash
                    await store.update(root)
                    return root

                ag = Record("agreement", {"provider": hexpk(alice), "requester": hexpk(bob), "terms": "garden help", "price": 30})
                ag.sign("provider", alice).sign("requester", bob)
                ful = Record("fulfilment", {"agreement": ag.id, "requester": hexpk(bob), "note": "delivered"}).sign("requester", bob)
                root1 = await publish([ag, ful])
                roots = await read_roots(env.client, sid)
                assert roots == [EMPTY_ROOT, root1]
                print("PASS published 2 signed records; the on-chain root equals the DataStore root:", root1.hex()[:16])

                # ---- third party: proof of inclusion against the ON-CHAIN root, then signature check -------------
                proof = await ds.get_proof_of_inclusion_by_key(ag.key.encode(), sid)
                value = ag.to_json().encode()
                assert proof.valid() and proof.root_hash() == roots[-1]
                assert proof.node_hash == leaf_hash(ag.key.encode(), value)
                assert verify_record(Record.from_json(value.decode()), known) == []
                print("PASS inclusion proof matches the on-chain root, and the record's party signatures verify")
                forged = ag.to_json().replace('"price": 30', '"price": 3000').encode()
                assert leaf_hash(ag.key.encode(), forged) != proof.node_hash
                print("PASS an edited record does not match the committed leaf")
                assert any("invalid" in p for p in verify_record(Record.from_json(forged.decode()), known))
                print("PASS ...and fails its signature check even if a writer committed it")

                # ---- only the owner can move the root ---------------------------------------------------------
                await store.update(root1, signer=mallory, ok=False, expect={"BAD_AGGREGATE_SIGNATURE"}, label="dl not-owner")
                print("PASS a non-owner cannot publish a root")

                # ---- later updates; old proofs go stale; policy reads the verified records --------------------
                dis = Record("dispute", {"agreement": ag.id, "complainant": hexpk(carol), "reason": "n/a"}).sign("complainant", carol)
                ag2 = Record("agreement", {"provider": hexpk(carol), "requester": hexpk(alice), "terms": "tutoring", "price": 20})
                ag2.sign("provider", carol).sign("requester", alice)
                ful2 = Record("fulfilment", {"agreement": ag2.id, "requester": hexpk(alice)}).sign("requester", alice)
                root2 = await publish([dis, ag2, ful2])
                roots = await read_roots(env.client, sid)
                assert roots == [EMPTY_ROOT, root1, root2] and root1 != root2
                assert proof.root_hash() != roots[-1]          # a proof from the old root is visibly stale
                print("PASS root history on chain:", [r.hex()[:8] for r in roots], "(the old proof no longer matches the latest root)")

                kvs = await ds.get_keys_values(sid)
                from mutual_credit.records import RecordStore
                rs = RecordStore()
                for node in kvs:
                    rs.kv[bytes(node.key).decode()] = bytes(node.value).decode()
                recs = {k: Record.from_json(v) for k, v in rs.kv.items()}
                # the stranger's dispute is rejected (not a party); the genuine fulfilments feed the policy
                assert any("not a party" in p for p in verify_record(dis, known, recs))
                got_carol = attestations_for(hexpk(carol), rs, known, {hexpk(alice), hexpk(bob)})
                got_alice = attestations_for(hexpk(alice), rs, known, {hexpk(alice), hexpk(bob)})
                assert [a.kind for a in got_alice] == ["fulfilled"] and [a.kind for a in got_carol] == ["fulfilled"]
                pol = attested(fixed(-100, 100), bonus=20, penalty=40, max_adjust=60)
                print("PASS verified records from the store feed the limit policy:",
                      pol(AccountStats(0, attestations=tuple(got_alice)), 10 ** 6))
        for k_, v in env.costs.items():
            if k_.startswith("dl"):
                print(f"   cost {k_:12s} {v:>12,}")


def test_datalayer_store():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
