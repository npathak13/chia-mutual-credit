"""Three communities, one atomic trade across two hops (X -> Y -> Z), and a hostile community acting on another's accounts.

alice (X) pays gateway gx (X); inside Y, gateway gyx pays gateway gyz (transit); gateway gz (Z) pays carol (Z).
Six spends, three local pairs, tied into ONE cycle by ASSERT_CONCURRENT_SPEND:
alice -> carol's coin, gz -> gyz's coin, gyx -> gx's coin; and each pair is tied by its payment messages.
"""
import asyncio

from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from chia_rs import AugSchemeMPL
from chia_rs.sized_ints import uint64

from mutual_credit import batch as B
from mutual_credit.fixture import Community, environment

MSG = {"MESSAGE_NOT_SENT_OR_RECEIVED"}
RT = {"GENERATOR_RUNTIME_ERROR"}
CONC = {"ASSERT_CONCURRENT_SPEND_FAILED"}


async def main():
    async with environment(n_funds=30) as env:
        X = await Community(env, seed=20).setup()
        Y = await Community(env, seed=80).setup()
        Z = await Community(env, seed=140).setup()
        k = lambda i: AugSchemeMPL.key_gen(bytes([i]) * 32)
        alice = await X.enroll(k(1), -500, 500)
        gx = await X.enroll(k(2), -1000, 10_000)
        gyx = await Y.enroll(k(3), -1000, 10_000)
        gyz = await Y.enroll(k(4), -1000, 10_000)
        gz = await Z.enroll(k(5), -1000, 10_000)
        carol = await Z.enroll(k(6), -500, 500)
        print("PASS three independent communities enrolled")

        def legs(n_x, n_y, n_z, **kw):
            lk = kw.get("links", {})
            a = X.half(alice, 0, n_x, gx, link=lk.get("alice", carol.coin.name()))
            b = X.half(gx, 1, n_x, alice)
            c = Y.half(gyx, 0, n_y, gyz, link=lk.get("gyx", gx.coin.name()))
            d = Y.half(gyz, 1, n_y, gyx)
            e = Z.half(gz, 0, n_z, carol, link=lk.get("gz", gyz.coin.name()))
            f = Z.half(carol, 1, n_z, gz)
            return dict(a=a, b=b, c=c, d=d, e=e, f=f)

        def bundle(t, names):
            return [t[n][0] for n in names], [t[n][1] for n in names]

        async def settle(t, n_x, n_y, n_z):
            await X.advance(alice, t["a"][0], -n_x); await X.advance(gx, t["b"][0], n_x)
            await Y.advance(gyx, t["c"][0], -n_y); await Y.advance(gyz, t["d"][0], n_y)
            await Z.advance(gz, t["e"][0], -n_z); await Z.advance(carol, t["f"][0], n_z)

        t = legs(100, 60, 30)
        spends, sigs = bundle(t, "abcdef")
        await env.push(spends, sigs, label="multihop")
        await env.farm()
        await settle(t, 100, 60, 30)
        for name, accts in (("X", (alice, gx)), ("Y", (gyx, gyz)), ("Z", (gz, carol))):
            assert sum(a.balance for a in accts) == 0
        print("PASS two-hop atomic trade: X", [alice.balance, gx.balance], "Y", [gyx.balance, gyz.balance],
              "Z", [gz.balance, carol.balance], "(each community sums to zero)")

        # any missing leg breaks the whole trade; so does a broken link
        t = legs(10, 6, 3)
        for label, names in [("no-Z-leg", "abcd"), ("no-Y-leg", "abef"), ("no-X-leg", "cdef"),
                             ("no-transit-pair-partner", "abcef"), ("only-middle", "cd")]:
            spends, sigs = bundle(t, names)
            await env.push(spends, sigs, ok=False, expect=CONC | MSG, label=label)
            print("PASS rejected:", label)
        for label, who in [("alice", "alice"), ("gyx", "gyx"), ("gz", "gz")]:
            bad = legs(10, 6, 3, links={who: bytes(32)})
            spends, sigs = bundle(bad, "abcdef")
            await env.push(spends, sigs, ok=False, expect=CONC, label=f"broken-link-{label}")
            print(f"PASS rejected: {label}'s link points at the wrong coin")
        big = legs(10, 6, 5000)                         # Z's gateway would pass its exposure floor (-1000)
        spends, sigs = bundle(big, "abcdef")
        await env.push(spends, sigs, ok=False, expect=RT, label="exposure-z")
        print("PASS rejected: the last hop exceeds that gateway's exposure limit")
        print(f"   cost two-hop trade {env.costs['multihop']:,}")

        # ---- a hostile community cannot act on another community's accounts ------------------------------
        # Y's quorum signs approvals as usual, but X's accounts only accept messages from X's governance.
        renew_msg = B.msg_renew(alice.id, alice.expiry, alice.expiry + 500)
        ycs, ysigs = await Y.approve([renew_msg])
        steal = X.gov_update_spend(alice, 0, alice.expiry + 500)
        await env.push([ycs, steal], ysigs, ok=False, expect=MSG, label="foreign-renewal")
        print("PASS a foreign community's governance cannot renew (or freeze) another community's account")
        lim_msg = B.msg_limits(alice.id, alice.floor, alice.ceil, -10 ** 6, 10 ** 6)
        ycs, ysigs = await Y.approve([lim_msg])
        steal = X.gov_update_spend(alice, 1, [-10 ** 6, 10 ** 6])
        await env.push([ycs, steal], ysigs, ok=False, expect=MSG | RT, label="foreign-limits")
        print("PASS ...nor change its credit limits")
        # and Y cannot mint members into X by using X's ticket with Y's approval
        ticket = await X.new_ticket()
        pk = bytes(k(7).get_g1())
        aid = st.generate_launcher_coin(ticket, uint64(1)).name()
        genesis = X.inner(aid, pk, 10_000_000, 0, -10 ** 6, 10 ** 6)
        _, ls = st.launch_conditions_and_coinsol(ticket, genesis, [], uint64(1))
        ts = make_spend(ticket, X.ticket_puzzle, Program.to([ticket.parent_coin_info, pk, -10 ** 6, 10 ** 6, 10_000_000, X.gov_state()]))
        m = Program.to([b"mc/enroll/v3", aid, pk, -10 ** 6, 10 ** 6, 10_000_000]).get_tree_hash()
        ycs, ysigs = await Y.approve([m])
        await env.push([ycs, ts, ls], ysigs, ok=False, expect=MSG | RT, label="foreign-enroll")
        print("PASS a foreign community cannot enroll members into this one")


def test_multihop_and_hostile_community():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
