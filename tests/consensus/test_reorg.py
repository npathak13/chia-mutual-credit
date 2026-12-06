"""Chain reorganisation (simulated with SpendSim.rewind, which also clears the mempool): blocks are undone, a payment disappears, a conflicting one takes its place.
Checks that nothing in the design depends on a block surviving, and that the indexer recovers the right state."""
import asyncio
import copy

from chia_rs import AugSchemeMPL
from chia_rs.sized_ints import uint32

from mutual_credit.fixture import Community, environment
from mutual_credit.indexer import AccountIndexer


async def main():
    async with environment() as env:
        C = await Community(env, seed=20).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await C.enroll(k(1), -500, 500)
        bob = await C.enroll(k(2), -500, 500)
        carol = await C.enroll(k(3), -500, 500)
        ix = AccountIndexer(env.client, C)

        before = {n: copy.copy(a) for n, a in (("alice", alice), ("bob", bob), ("carol", carol))}
        h = int(env.sim.get_height())
        # a payment lands...
        d, ds = C.half(alice, 0, 40, bob)
        c, cs_ = C.half(bob, 1, 40, alice)
        await env.push([d, c], [ds, cs_], label="alice-pays-bob")
        await env.farm()
        await C.advance(alice, d, -40); await C.advance(bob, c, +40)
        assert (await ix.load(alice.id)).balance == -40
        print("PASS before the reorg the indexer sees alice at -40")

        # ...then the chain reorganises past it
        await env.sim.rewind(uint32(h))
        s = await ix.load(alice.id)
        assert s.balance == 0 and s.coin.name() == before["alice"].coin.name() and not s.history
        print("PASS after rewinding past the payment the indexer reports alice back at 0, on her original coin")

        # the same bundle can be mined again if nothing conflicts...
        await env.push([d, c], [ds, cs_], label="replay-after-reorg")
        await env.farm()
        assert (await ix.load(alice.id)).balance == -40
        print("PASS the original bundle was re-accepted after the reorg (its inputs were unspent again)")
        # ...but if a CONFLICTING payment was mined instead, the original is dead
        await env.sim.rewind(uint32(h))
        alice, bob, carol = before["alice"], before["bob"], before["carol"]
        await C.pay(alice, carol, 10)
        assert (await ix.load(alice.id)).balance == -10 and (await ix.load(carol.id)).balance == 10
        assert (await ix.load(bob.id)).balance == 0
        await env.push([d, c], [ds, cs_], ok=False, label="loser-after-reorg")
        print("PASS a conflicting payment mined in the new fork kills the old one; the indexer shows only the winning history")
        s = await ix.load(alice.id)
        assert [(t.amount, t.payee == carol.id) for t in s.history] == [(10, True)]


def test_reorg():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
