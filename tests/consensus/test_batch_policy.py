"""End to end: a limit POLICY proposes limits, the batch tool builds and audits a Merkle batch, the quorum signs only the
root, and anyone executes the pre-authorised limit changes on chain. Also: the audit catches a bad batch."""
import asyncio

from chia_rs import AugSchemeMPL

from mutual_credit import batch as B
from mutual_credit.fixture import Community, environment
from mutual_credit.policy import AccountStats, tiers

RT = {"GENERATOR_RUNTIME_ERROR"}
MSG = {"MESSAGE_NOT_SENT_OR_RECEIVED"}
MAX_CREDIT = 10 ** 6


async def main():
    async with environment() as env:
        C = await Community(env, seed=20, max_credit=MAX_CREDIT).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await C.enroll(k(1), -100, 100)
        bob = await C.enroll(k(2), -100, 100)
        carol = await C.enroll(k(3), -100, 100)
        volume = {alice.id: 0, bob.id: 0, carol.id: 0}
        for payer, payee, amt in [(alice, bob, 40), (bob, carol, 30), (carol, alice, 20), (alice, bob, 10)]:
            await C.pay(payer, payee, amt)
            volume[payer.id] += amt
            volume[payee.id] += amt
        print("balances", {n: a.balance for n, a in zip("abc", (alice, bob, carol))}, "volume", {k_.hex()[:6]: v for k_, v in volume.items()})

        # 1. a reference policy turns verifiable history into PROPOSED limits (see docs/how-it-works.md, "Credit limits")
        policy = tiers([(0, 50), (60, 250)])      # more verified volume, larger symmetric limit
        proposals = {}
        for a in (alice, bob, carol):
            proposals[a.id] = policy(AccountStats(a.balance, volume[a.id]), MAX_CREDIT)
        print("policy proposals", {k_.hex()[:6]: v for k_, v in proposals.items()})

        # 2. the batch tool builds the tree; the quorum can re-derive and audit it before signing
        items = [B.item("limits", id=a.id.hex(), floor=a.floor, ceil=a.ceil,
                        new_floor=proposals[a.id][0], new_ceil=proposals[a.id][1])
                 for a in (alice, bob, carol)]
        batch = B.Batch(items)
        chain = {a.id.hex(): dict(expiry=a.expiry, floor=a.floor, ceil=a.ceil, balance=a.balance) for a in (alice, bob, carol)}
        assert B.audit(batch, chain, MAX_CREDIT) == []
        assert B.Batch.from_json(batch.to_json()).root == batch.root
        print("PASS batch audit clean; the file round-trips to the same root")

        # the audit catches batches the quorum must not sign
        bad_items = [
            B.item("limits", id=alice.id.hex(), floor=alice.floor, ceil=alice.ceil, new_floor=-5, new_ceil=5),   # excludes balance
            B.item("limits", id=bob.id.hex(), floor=-999, ceil=100, new_floor=-50, new_ceil=50),                  # stale old limits
            B.item("limits", id=carol.id.hex(), floor=carol.floor, ceil=carol.ceil, new_floor=-10 ** 7, new_ceil=10),  # over the cap
            B.item("renew", id=alice.id.hex(), old=1, new=99),                                                      # stale expiry
            B.item("renew", id="00" * 32, old=1, new=99),                                                           # unknown account
        ]
        problems = B.audit(B.Batch(bad_items), chain, MAX_CREDIT)
        assert len(problems) >= 5, problems
        for pr in problems:
            print("   audit:", pr)
        print("PASS audit flags", len(problems), "problems in a deliberately bad batch")

        # 3. the quorum signs ONE thing, the root; then ANYONE executes the items with no signature
        await C.set_auth(batch.root, label="set-auth")
        print("PASS quorum installed the batch root")
        entries = [(batch.items[i].message(), batch.proof(i)) for i in (0, 1)]       # MAX_BATCH = 2 per spend
        ex = C.execute_spend(entries)
        spends = [ex, C.gov_update_spend(alice, 1, list(proposals[alice.id])), C.gov_update_spend(bob, 1, list(proposals[bob.id]))]
        await env.push(spends, [], label="execute-batch")
        await env.farm()
        await C.advance_gov(ex)
        alice.floor, alice.ceil = proposals[alice.id]
        bob.floor, bob.ceil = proposals[bob.id]
        await C.advance(alice, spends[1], 0)
        await C.advance(bob, spends[2], 0)
        print("PASS two policy-proposed limit changes executed with no signatures:",
              {n: (a.floor, a.ceil) for n, a in (("alice", alice), ("bob", bob))})
        # the same item cannot be replayed, and a changed proposal is not in the tree
        ex = C.execute_spend([entries[0]])
        await env.push([ex, C.gov_update_spend(alice, 1, list(proposals[alice.id]))], [], ok=False, expect=MSG, label="replay")
        wrong = (B.msg_limits(carol.id, carol.floor, carol.ceil, -999, 999), batch.proof(2))
        ex = C.execute_spend([wrong])
        await env.push([ex], [], ok=False, expect=RT, label="not-in-tree")
        print("PASS replay and an altered proposal are both rejected")
        for a in (alice, bob):
            assert a.floor <= 0 <= a.ceil and a.floor <= a.balance <= a.ceil


def test_batch_and_policy_end_to_end():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
