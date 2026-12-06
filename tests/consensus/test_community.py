"""SpendSim consensus tests for the stateless community protocol (puzzles/community).

Membership is proved by ticket ancestry (ticket.clsp), so payments spend only the two
participating accounts; no community coin exists on the payment path.
"""
import asyncio
from dataclasses import dataclass
from typing import Optional

from chia._tests.util.spend_sim import sim_and_client
from chia.types.blockchain_format.coin import Coin
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from chia_rs import AugSchemeMPL, G2Element, SpendBundle
from chia_rs.sized_ints import uint64

from mutual_credit.harness import compile_puzzle, sim_constants

ONE = uint64(1)
FAR = 10_000_000  # an expiry far in the future
FLOOR, CEIL = -100, 100


@dataclass
class Acct:
    id: bytes
    sk: object
    coin: Coin
    lineage: object
    tparent: bytes
    expiry: int
    balance: int = 0

    @property
    def pk(self):
        return bytes(self.sk.get_g1())


async def main():
    amod = compile_puzzle("community/account.clsp")
    tmod = compile_puzzle("community/ticket.clsp")
    constants = sim_constants()
    keys = [AugSchemeMPL.key_gen(bytes([i]) * 32) for i in range(1, 10)]
    admin, rogue_sk = keys[0], keys[8]
    admin_pk = bytes(admin.get_g1())
    funding = Program.to(1)  # anyone-can-spend, simulator only
    ticket_puzzle = tmod.curry(tmod.get_tree_hash(), st.SINGLETON_MOD_HASH,
                               st.SINGLETON_LAUNCHER_HASH, admin_pk, amod.get_tree_hash())
    T = ticket_puzzle.get_tree_hash()
    config = Program.to([st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH, T, admin_pk])

    def inner(a_id, pk, expiry, bal, floor=FLOOR, ceil=CEIL):
        return amod.curry(amod.get_tree_hash(), config, a_id, pk, floor, ceil, expiry, bal)

    def full_puzzle(a_id, inner_puzzle):
        return st.puzzle_for_singleton(a_id, inner_puzzle)

    def acct_inner(a):
        return inner(a.id, a.pk, a.expiry, a.balance)

    def peer_tuple(a, balance=None):
        return [a.id, a.pk, FLOOR, CEIL, a.expiry, a.balance if balance is None else balance]

    async with sim_and_client(defaults=constants) as (sim, client):
        for _ in range(14):
            await sim.farm_block(funding.get_tree_hash())
        funds = [r.coin for r in await client.get_coin_records_by_puzzle_hash(
            funding.get_tree_hash(), include_spent_coins=False)]
        assert len(funds) >= 14
        fund_iter = iter(funds)

        async def push(spends, sigs=(), ok=True, expect=None, label=""):
            sig = AugSchemeMPL.aggregate(list(sigs)) if sigs else G2Element()
            status, error = await client.push_tx(SpendBundle(spends, sig))
            if ok:
                assert error is None and status.name == "SUCCESS", (label, status, error)
            else:
                assert status.name != "SUCCESS", (label, "attack was accepted")
                name = error.name if error else status.name
                print("   rejected:", name)
                if expect:
                    assert name in expect, (label, name, expect)

        async def farm():
            await sim.farm_block()

        def sign(coin, key, msg_tree):
            return AugSchemeMPL.sign(
                key, Program.to(msg_tree).get_tree_hash() + coin.name()
                + constants.AGG_SIG_ME_ADDITIONAL_DATA)

        async def new_ticket():
            fund = next(fund_iter)
            cond = Program.to([[51, T, 1], [51, funding.get_tree_hash(), int(fund.amount) - 1]])
            await push([make_spend(fund, funding, cond)])
            await farm()
            return Coin(fund.name(), T, ONE)

        # ---- enrollment -------------------------------------------------------------
        async def enroll(name, sk, expiry=FAR, attack=None, ticket=None):
            ticket = ticket or await new_ticket()
            pk = bytes(sk.get_g1())
            zero_bal = 1 if attack == "nonzero" else 0
            _, launcher_spend = st.launch_conditions_and_coinsol(
                ticket, inner(b"", pk, expiry, 0), [], ONE)  # placeholder, rebuilt below
            a_id = launcher_spend.coin.name()
            genesis = inner(a_id, pk, expiry, zero_bal)
            _, launcher_spend = st.launch_conditions_and_coinsol(ticket, genesis, [], ONE)
            assert launcher_spend.coin.name() == a_id
            floor_signed = FLOOR
            floor_spent = -500 if attack == "tampered-params" else FLOOR
            sol = [ticket.parent_coin_info, pk, floor_spent, CEIL, expiry]
            tspend = make_spend(ticket, ticket_puzzle, Program.to(sol))
            signer = rogue_sk if attack == "wrong-admin" else admin
            sig = sign(ticket, signer, [b"mc/enroll/v3", a_id, pk, floor_signed, CEIL, expiry])
            spends = [tspend] + ([] if attack == "no-launch" else [launcher_spend])
            ok = attack is None
            await push(spends, [sig], ok=ok, label=f"enroll {name} {attack}",
                       expect={"ASSERT_ANNOUNCE_CONSUMED_FAILED", "BAD_AGGREGATE_SIGNATURE"})
            print("PASS enrollment", name, attack or "valid")
            if ok:
                await farm()
                coin = Coin(a_id, full_puzzle(a_id, genesis).get_tree_hash(), ONE)
                rec = await client.get_coin_record_by_name(coin.name())
                assert rec is not None and not rec.spent
                return Acct(a_id, sk, coin, st.lineage_proof_for_coinsol(launcher_spend),
                            ticket.parent_coin_info, expiry)
            return ticket

        # attacks on enrollment (each leaves its ticket unspent, so reuse one)
        t = await new_ticket()
        await enroll("x", keys[1], attack="no-launch", ticket=t)
        await enroll("x", keys[1], attack="nonzero", ticket=t)
        await enroll("x", keys[1], attack="wrong-admin", ticket=t)
        await enroll("x", keys[1], attack="tampered-params", ticket=t)

        alice = await enroll("alice", keys[1], ticket=t)
        # a spent ticket cannot mint a second member
        await push([make_spend(t, ticket_puzzle,
                               Program.to([t.parent_coin_info, keys[2].get_g1().__bytes__(), FLOOR, CEIL, FAR]))],
                   [sign(t, admin, [b"mc/enroll/v3", b"x", b"x", FLOOR, CEIL, FAR])],
                   ok=False, label="ticket reuse")
        print("PASS enrollment ticket-reuse")
        bob = await enroll("bob", keys[2])
        charlie = await enroll("charlie", keys[3])
        dave = await enroll("dave", keys[4])
        accounts = [alice, bob, charlie, dave]

        # ---- payments ---------------------------------------------------------------
        def pay_msg(payer, payee, amount):
            return [b"mc/v3", payer.id, payee.id, amount]

        def side(a, role, amount, peer, *, peer_balance=None, peer_pk=None, tparent=None,
                 signer=None, amount_sig=None):
            pt = peer_tuple(peer, peer_balance)
            if peer_pk is not None:
                pt[1] = peer_pk
            sol = [role, amount, pt, tparent if tparent is not None else a.tparent]
            cs = make_spend(a.coin, full_puzzle(a.id, acct_inner(a)),
                            st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
            m_amount = amount if amount_sig is None else amount_sig
            msg = pay_msg(a, peer, m_amount) if role == 0 else pay_msg(peer, a, m_amount)
            return cs, sign(a.coin, signer or a.sk, msg)

        async def advance(a, cs, delta=0, expiry=None):
            a.balance += delta
            if expiry is not None:
                a.expiry = expiry
            a.lineage = st.lineage_proof_for_coinsol(cs)
            a.coin = Coin(a.coin.name(), full_puzzle(a.id, acct_inner(a)).get_tree_hash(), ONE)
            rec = await client.get_coin_record_by_name(a.coin.name())
            assert rec is not None and not rec.spent

        def build(payer, payee, amount, attack=None):
            d, ds = side(payer, 0, amount, payee,
                         signer=admin if attack == "wrong-key" else None)
            c, cs_ = side(payee, 1, amount + (1 if attack == "mismatch" else 0), payer,
                          peer_balance=payer.balance + (1 if attack == "wrong-state" else 0),
                          peer_pk=bytes(rogue_sk.get_g1()) if attack == "wrong-peer-pk" else None)
            if attack == "debit-only":
                return [d], [ds], (d, c)
            if attack == "credit-only":
                return [c], [cs_], (d, c)
            return [d, c], [ds, cs_], (d, c)

        async def settle(payer, payee, amount, parts):
            d, c = parts
            await advance(payer, d, -amount)
            await advance(payee, c, +amount)
            assert sum(x.balance for x in accounts) == 0

        MSG = {"MESSAGE_NOT_SENT_OR_RECEIVED"}

        async def trade(payer, payee, amount, attack=None, expect=None):
            spends, sigs, parts = build(payer, payee, amount, attack)
            ok = attack is None
            await push(spends, sigs, ok=ok, expect=expect, label=f"trade {attack}")
            if ok:
                await farm()
                await settle(payer, payee, amount, parts)
            print("PASS trade", attack or amount, [x.balance for x in accounts])

        # Milestone 2: Bob pays Alice, then Alice pays Charlie without Bob participating
        await trade(bob, alice, 30)
        bob_coin = bob.coin.name()
        await trade(alice, charlie, 20)
        assert [x.balance for x in accounts] == [10, -30, 20, 0]
        assert bob.coin.name() == bob_coin, "Bob's coin must be untouched"

        for attack, exp in [("debit-only", MSG), ("credit-only", MSG), ("mismatch", MSG),
                            ("wrong-key", {"BAD_AGGREGATE_SIGNATURE"}), ("wrong-state", MSG),
                            ("wrong-peer-pk", MSG)]:
            await trade(alice, charlie, 5, attack, exp)

        RT = {"GENERATOR_RUNTIME_ERROR"}
        for amt, label in [(81, "ceiling"), (0, "zero"), (-1, "negative")]:
            await trade(alice, charlie, amt, label, RT)
        await trade(bob, alice, 71, "floor", RT)

        # Milestone 3: independent pairs settle concurrently, in the same block
        s1, g1, p1 = build(alice, charlie, 10)
        s2, g2, p2 = build(bob, dave, 15)
        await push(s1, g1, label="concurrent 1")
        await push(s2, g2, label="concurrent 2")
        await farm()
        await settle(alice, charlie, 10, p1)
        await settle(bob, dave, 15, p2)
        r1 = await client.get_coin_record_by_name(alice.coin.name())
        r2 = await client.get_coin_record_by_name(bob.coin.name())
        assert r1.confirmed_block_index == r2.confirmed_block_index
        print("PASS concurrent settlement: two disjoint payments in block",
              r1.confirmed_block_index, [x.balance for x in accounts])

        # ...but one account cannot be in two payments in the same block
        s3, g3, p3 = build(alice, charlie, 1)
        s4, g4, _p4 = build(alice, dave, 1)
        await push(s3, g3, label="contention 1")
        await push(s4, g4, ok=False, label="contention 2")
        print("PASS per-account contention: second payment touching Alice rejected")
        await farm()  # includes bundle 3
        await settle(alice, charlie, 1, p3)

        # ---- counterfeit members ----------------------------------------------------
        # (a) genuine account code, launched directly with a +100 balance, no ticket.
        fund = next(fund_iter)
        fake_id = st.generate_launcher_coin(fund, ONE).name()
        fake_inner = inner(fake_id, bytes(rogue_sk.get_g1()), FAR, 100)
        fconds, fls = st.launch_conditions_and_coinsol(fund, fake_inner, [], ONE)
        fconds.append(Program.to([51, funding.get_tree_hash(), int(fund.amount) - 1]))
        await push([make_spend(fund, funding, Program.to(fconds)), fls])
        await farm()
        fake = Acct(fake_id, rogue_sk,
                    Coin(fake_id, full_puzzle(fake_id, fake_inner).get_tree_hash(), ONE),
                    st.lineage_proof_for_coinsol(fls), b"\x00" * 32, FAR, 100)
        for tp, label in [(fund.name(), "fake-fund-parent"),
                          (alice.tparent, "fake-borrowed-ticket-proof")]:
            fake.tparent = tp
            d, ds = side(fake, 0, 30, alice)
            c, cs_ = side(alice, 1, 30, fake)
            await push([d, c], [ds, cs_], ok=False, expect=RT, label=label)
            print("PASS counterfeit (no ticket ancestry)", label)

        # (b) account with different code (anyone-can-spend inner) used as a payee: the
        # payer's pinned peer puzzle hash cannot match it.
        rogue_inner = Program.to(1)
        rfund = next(fund_iter)
        rid = st.generate_launcher_coin(rfund, ONE).name()
        rconds, rls = st.launch_conditions_and_coinsol(rfund, rogue_inner, [], ONE)
        rconds.append(Program.to([51, funding.get_tree_hash(), int(rfund.amount) - 1]))
        await push([make_spend(rfund, funding, Program.to(rconds)), rls])
        await farm()
        rogue = Acct(rid, rogue_sk, Coin(rid, full_puzzle(rid, rogue_inner).get_tree_hash(), ONE),
                     st.lineage_proof_for_coinsol(rls), b"", FAR, 0)
        d, ds = side(alice, 0, 5, rogue)
        msg = Program.to(pay_msg(alice, rogue, 5)).get_tree_hash()
        alice_full = full_puzzle(alice.id, acct_inner(alice)).get_tree_hash()
        rsol = Program.to([[67, 18, msg, alice_full],
                           [51, rogue_inner.get_tree_hash(), 1]])
        rcs = make_spend(rogue.coin, full_puzzle(rid, rogue_inner),
                         st.solution_for_singleton(rogue.lineage, ONE, rsol))
        await push([d, rcs], [ds], ok=False, expect=MSG, label="rogue-code")
        print("PASS counterfeit (different account code)")

        # ---- membership expiry and renewal -----------------------------------------
        h = sim.get_height()
        erin = await enroll("erin", keys[5], expiry=int(h) + 12)
        accounts.append(erin)
        await trade(erin, alice, 7)  # before expiry
        while int(sim.get_height()) < erin.expiry:
            await farm()
        await trade(erin, alice, 3, "expired-payer", {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED"})
        await trade(alice, erin, 3, "expired-payee", {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED"})
        await trade(alice, charlie, 2)  # the rest of the community is unaffected

        async def renew(a, new_expiry, signer):
            sol = [2, new_expiry, [], a.tparent]
            cs = make_spend(a.coin, full_puzzle(a.id, acct_inner(a)),
                            st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
            return cs, sign(a.coin, signer, [b"mc/renew/v3", a.id, new_expiry])

        cs, sig = await renew(erin, int(sim.get_height()) + 1000, rogue_sk)
        await push([cs], [sig], ok=False, expect={"BAD_AGGREGATE_SIGNATURE"}, label="renew-bad")
        print("PASS renewal rejected without admin signature")
        new_expiry = int(sim.get_height()) + 1000
        cs, sig = await renew(erin, new_expiry, admin)
        await push([cs], [sig], label="renew")
        await farm()
        await advance(erin, cs, 0, new_expiry)
        print("PASS renewal with admin signature")
        await trade(erin, alice, 3)
        assert sum(x.balance for x in accounts) == 0
        print("PASS stateless multilateral settlement:", [x.balance for x in accounts])


def test_community_consensus():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
