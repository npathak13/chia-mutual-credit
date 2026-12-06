"""Owner-signed actions that need no governance: tightening one's own limits, and closing an account."""
import asyncio

from chia_rs import AugSchemeMPL

from mutual_credit.fixture import Community, environment

RT = {"GENERATOR_RUNTIME_ERROR"}
BAD = {"BAD_AGGREGATE_SIGNATURE"}


async def main():
    async with environment() as env:
        C = await Community(env, seed=20).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await C.enroll(k(1), -500, 500)
        gw = await C.enroll(k(2), -1000, 10_000)
        carol = await C.enroll(k(3), -100, 100)
        await C.pay(alice, gw, 50)                       # alice -50, gw +50

        # ---- tighten: the owner may only reduce their own exposure ---------------------------------
        def tighten(a, nf, nc, signer=None):
            return C.owner_update(a, 4, [nf, nc], [b"mc/tighten/v3", a.id, a.floor, a.ceil, nf, nc], signer)
        for label, nf, nc, signer, expect in [
            ("loosen-floor", -600, 500, None, RT), ("loosen-ceiling", -500, 600, None, RT),
            ("excludes-balance", -40, 500, None, RT),          # balance is -50
            ("positive-floor", 10, 500, None, RT), ("negative-ceiling", -100, -1, None, RT),
            ("not-the-owner", -100, 200, gw.sk, BAD),
        ]:
            cs, sig = tighten(alice, nf, nc, signer)
            await env.push([cs], [sig], ok=False, expect=expect, label="T " + label)
            print("PASS tighten rejected:", label)
        cs, sig = tighten(alice, -100, 200)
        await env.push([cs], [sig], label="tighten")
        await env.farm()
        alice.floor, alice.ceil = -100, 200
        await C.advance(alice, cs, 0)
        print("PASS owner tightened own limits to (-100, 200) with no governance")
        d, ds = C.half(alice, 0, 60, gw)                 # would reach -110
        c, cs_ = C.half(gw, 1, 60, alice)
        await env.push([d, c], [ds, cs_], ok=False, expect=RT, label="past-new-floor")
        await C.pay(alice, gw, 40)                       # reaches -90, inside the new floor
        print("PASS payments respect the new limits", [alice.balance, gw.balance])

        # ---- close: only at a zero balance, only by the owner --------------------------------------
        def close(a, signer=None):
            return C.owner_update(a, 5, 0, [b"mc/close/v3", a.id], signer)
        cs, sig = close(alice)
        await env.push([cs], [sig], ok=False, expect=RT, label="close-nonzero")
        print("PASS closing with a non-zero balance is rejected")
        cs, sig = close(carol, signer=gw.sk)
        await env.push([cs], [sig], ok=False, expect=BAD, label="close-not-owner")
        print("PASS closing someone else's account is rejected")
        cs, sig = close(carol)
        await env.push([cs], [sig], label="close")
        await env.farm()
        rec = await env.client.get_coin_record_by_name(carol.coin.name())
        kids = await env.client.get_coin_records_by_parent_ids([carol.coin.name()])
        assert rec.spent and not [r for r in kids if r.coin.amount == 1 and r.coin.puzzle_hash != env.funding.get_tree_hash()]
        print("PASS closed a zero-balance account: its singleton was melted (no successor coin)")
        d, ds = C.half(gw, 0, 5, carol)
        c, cs_ = C.half(carol, 1, 5, gw)
        await env.push([d, c], [ds, cs_], ok=False, label="pay-closed")
        print("PASS a closed account can no longer receive payments")
        for k_, v in env.costs.items():
            if k_ in ("tighten", "close"):
                print(f"   cost {k_:10s} {v:>12,}")


def test_owner_actions():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
