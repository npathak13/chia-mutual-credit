"""The indexer rebuilds every account's state and history from chain data alone, across every kind of spend."""
import asyncio

from chia_rs import AugSchemeMPL

from mutual_credit import batch as B
from mutual_credit.fixture import Community, environment
from mutual_credit.indexer import AccountIndexer, IndexError_


async def main():
    async with environment() as env:
        C = await Community(env, seed=20).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await C.enroll(k(1), -500, 500)
        bob = await C.enroll(k(2), -500, 500)
        carol = await C.enroll(k(3), -100, 100)
        dave = await C.enroll(k(4), -100, 100)

        await C.pay(alice, bob, 70)
        await C.pay(bob, carol, 25)
        await C.pay(carol, alice, 5)
        # owner tightening
        cs, sig = C.owner_update(alice, 4, [-200, 300], [b"mc/tighten/v3", alice.id, alice.floor, alice.ceil, -200, 300])
        await env.push([cs], [sig], label="tighten"); await env.farm()
        alice.floor, alice.ceil = -200, 300
        await C.advance(alice, cs, 0)
        # governance renewal and limit change
        msg = B.msg_renew(bob.id, bob.expiry, bob.expiry + 100)
        gcs, sigs = await C.approve([msg])
        up = C.gov_update_spend(bob, 0, bob.expiry + 100)
        await env.push([gcs, up], sigs, label="renew"); await env.farm()
        await C.advance_gov(gcs); bob.expiry += 100
        await C.advance(bob, up, 0)
        msg = B.msg_limits(carol.id, carol.floor, carol.ceil, -150, 150)
        gcs, sigs = await C.approve([msg])
        up = C.gov_update_spend(carol, 1, [-150, 150])
        await env.push([gcs, up], sigs, label="limits"); await env.farm()
        await C.advance_gov(gcs); carol.floor, carol.ceil = -150, 150
        await C.advance(carol, up, 0)
        # close a zero-balance account (dave never traded)
        cs, sig = C.owner_update(dave, 5, 0, [b"mc/close/v3", dave.id])
        await env.push([cs], [sig], label="close"); await env.farm()

        ix = AccountIndexer(env.client, C)
        for name, a in (("alice", alice), ("bob", bob), ("carol", carol)):
            s = await ix.load(a.id)
            assert (s.balance, s.floor, s.ceil, s.expiry) == (a.balance, a.floor, a.ceil, a.expiry), (name, s)
            assert s.coin.name() == a.coin.name() and not s.closed
            print(f"PASS indexed {name}: balance {s.balance} limits {(s.floor, s.ceil)} expiry {s.expiry}"
                  f" | {len(s.history)} transfers, events {s.events}")
        sa = await ix.load(alice.id)
        assert [(t.amount, t.payer == alice.id) for t in sa.history] == [(70, True), (5, False)]
        d = await ix.load(dave.id)
        assert d.closed and d.coin is None and d.events == ["closed"]
        print("PASS a closed account is reported closed, with no current coin")
        # an unknown or foreign account is rejected, not guessed at
        try:
            await ix.load(bytes(32)); raise AssertionError("expected failure")
        except Exception as e:
            assert not isinstance(e, AssertionError)
        print("PASS an unknown account id is rejected")
        Y = await Community(env, seed=80).setup()
        try:
            await AccountIndexer(env.client, Y).load(alice.id)
            raise AssertionError("expected failure")
        except IndexError_ as e:
            assert "not created by this community" in str(e)
        print("PASS an index for another community refuses to read this community's accounts")


def test_indexer():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
