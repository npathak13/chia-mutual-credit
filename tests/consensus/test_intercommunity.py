"""Atomic trades between two independent communities through gateway accounts. No token is involved.

Payer alice (community X) pays gateway gX (X); gateway gY (community Y) pays payee bob (Y).
Four spends in one bundle, chained with ASSERT_CONCURRENT_SPEND so they all happen or none does.
"""
import asyncio

from chia_rs import AugSchemeMPL

from mutual_credit.fixture import Community, environment

MSG = {"MESSAGE_NOT_SENT_OR_RECEIVED"}
RT = {"GENERATOR_RUNTIME_ERROR"}
CONC = {"ASSERT_CONCURRENT_SPEND_FAILED"}


async def main():
    async with environment() as env:
        X = await Community(env, seed=20).setup()
        Y = await Community(env, seed=80).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await X.enroll(k(1), -500, 500)
        gx = await X.enroll(k(2), -1000, 10_000)      # gateway in X: receives X units from members
        gy = await Y.enroll(k(3), -1000, 10_000)      # gateway in Y: floor = Y's exposure limit to X
        bob = await Y.enroll(k(4), -500, 500)
        print("PASS two independent communities, each with its own governance and members")

        def trade(payer, gw_in, gw_out, payee, comm_a, comm_b, n_in, n_out, **kw):
            """payer pays n_in (units of A) to gw_in; gw_out pays n_out (units of B) to payee."""
            link_p = kw.get("payer_link", payee.coin.name())
            link_g = kw.get("gateway_link", gw_in.coin.name())
            p_half, p_sig = comm_a.half(payer, 0, n_in, gw_in, link=link_p, sig_link=kw.get("payer_sig_link"))
            gi_half, gi_sig = comm_a.half(gw_in, 1, n_in, payer)
            go_half, go_sig = comm_b.half(gw_out, 0, n_out, payee, link=link_g)
            e_half, e_sig = comm_b.half(payee, 1, n_out, gw_out)
            return {"p": (p_half, p_sig), "gi": (gi_half, gi_sig), "go": (go_half, go_sig), "e": (e_half, e_sig)}

        async def settle(t, payer, gw_in, gw_out, payee, comm_a, comm_b, n_in, n_out):
            await comm_a.advance(payer, t["p"][0], -n_in)
            await comm_a.advance(gw_in, t["gi"][0], +n_in)
            await comm_b.advance(gw_out, t["go"][0], -n_out)
            await comm_b.advance(payee, t["e"][0], +n_out)

        def bundle(t, *names):
            return [t[n][0] for n in names], [t[n][1] for n in names]

        # ---- the trade: alice pays 100 X-units; bob receives 50 Y-units (rate 2:1) -----------------
        t = trade(alice, gx, gy, bob, X, Y, 100, 50)
        spends, sigs = bundle(t, "p", "gi", "go", "e")
        await env.push(spends, sigs, label="cross-trade")
        await env.farm()
        await settle(t, alice, gx, gy, bob, X, Y, 100, 50)
        assert alice.balance + gx.balance == 0 and gy.balance + bob.balance == 0
        print(f"PASS atomic cross-community trade: X {[alice.balance, gx.balance]}  Y {[gy.balance, bob.balance]}"
              "  (each community still sums to zero)")

        # ---- attacks ------------------------------------------------------------------------------
        t = trade(alice, gx, gy, bob, X, Y, 10, 5)
        for label, names, expect in [("x-leg-only", ("p", "gi"), CONC), ("y-leg-only", ("go", "e"), CONC),
                                     ("payer-without-payee-leg", ("p", "gi", "go"), MSG | CONC),
                                     ("payee-leg-without-payer", ("gi", "go", "e"), MSG | CONC)]:
            spends, sigs = bundle(t, *names)
            await env.push(spends, sigs, ok=False, expect=expect, label=label)
            print("PASS rejected:", label)
        bad = trade(alice, gx, gy, bob, X, Y, 10, 5, payer_link=bytes(32))
        spends, sigs = bundle(bad, "p", "gi", "go", "e")
        await env.push(spends, sigs, ok=False, expect=CONC, label="wrong-link")
        print("PASS rejected: payer's link points at the wrong coin")
        bad = trade(alice, gx, gy, bob, X, Y, 10, 5, payer_sig_link=bytes(32))
        spends, sigs = bundle(bad, "p", "gi", "go", "e")
        await env.push(spends, sigs, ok=False, expect={"BAD_AGGREGATE_SIGNATURE"}, label="link-not-signed")
        print("PASS rejected: signature does not cover the link actually used")
        # a plain payment cannot reuse a linked signature (the link cannot be stripped)
        plain, _ = X.half(alice, 0, 10, gx)
        _, linked_sig = X.half(alice, 0, 10, gx, link=bob.coin.name())
        gi_half, gi_sig = X.half(gx, 1, 10, alice)
        await env.push([plain, gi_half], [linked_sig, gi_sig], ok=False, expect={"BAD_AGGREGATE_SIGNATURE"},
                       label="strip-link")
        print("PASS rejected: stripping the link invalidates the signature")
        # direct cross-community payment: accounts only recognise peers of their own community
        d, ds = X.half(alice, 0, 10, bob)
        c, cs_ = Y.half(bob, 1, 10, alice)
        await env.push([d, c], [ds, cs_], ok=False, expect=MSG, label="direct-cross")
        print("PASS rejected: direct payment between members of different communities")
        # exposure limit: gY may not go below its floor (-1000)
        big = trade(alice, gx, gy, bob, X, Y, 100, 2000)
        spends, sigs = bundle(big, "p", "gi", "go", "e")
        await env.push(spends, sigs, ok=False, expect=RT, label="exposure-limit")
        print("PASS rejected: trade beyond the destination gateway's exposure limit")

        # ---- reverse direction reduces exposure --------------------------------------------------
        t = trade(bob, gy, gx, alice, Y, X, 40, 80)
        spends, sigs = bundle(t, "p", "gi", "go", "e")
        await env.push(spends, sigs, label="cross-trade-reverse")
        await env.farm()
        await settle(t, bob, gy, gx, alice, Y, X, 40, 80)
        assert alice.balance + gx.balance == 0 and gy.balance + bob.balance == 0
        print(f"PASS reverse trade: X {[alice.balance, gx.balance]}  Y {[gy.balance, bob.balance]}")
        for k_, v in env.costs.items():
            if k_.startswith("cross"):
                print(f"   cost {k_:22s} {v:>12,}")


def test_intercommunity_gateway():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
