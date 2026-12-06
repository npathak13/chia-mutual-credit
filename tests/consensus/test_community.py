"""SpendSim consensus tests for the stateless community protocol (puzzles/community).

Membership is proved by ticket ancestry (ticket.clsp), so payments spend only the two
participating accounts; no community coin exists on the payment path.
"""
import asyncio
from dataclasses import dataclass, field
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
class Gov:
    id: bytes
    coin: Coin
    lineage: object
    pks: list
    m: int
    pending: list
    root: object = field(default_factory=list)
    delegate: object = field(default_factory=list)
    freezer: object = field(default_factory=list)


UNSET = object()


@dataclass
class Acct:
    id: bytes
    sk: object
    coin: Coin
    lineage: object
    tparent: bytes
    expiry: int
    balance: int = 0
    floor: int = FLOOR
    ceil: int = CEIL

    @property
    def pk(self):
        return bytes(self.sk.get_g1())


async def main(max_credit=200):
    amod = compile_puzzle("community/account.clsp")
    tmod = compile_puzzle("community/ticket.clsp")
    umod = compile_puzzle("community/updates.clsp")   # supplied only when governance updates an account
    UPDATE_HASH = umod.get_tree_hash()
    constants = sim_constants()
    gmod = compile_puzzle("community/governance.clsp")
    keys = [AugSchemeMPL.key_gen(bytes([i]) * 32) for i in range(1, 10)]
    rogue_sk = keys[8]
    gkeys = [AugSchemeMPL.key_gen(bytes([20 + i]) * 32) for i in range(5)]   # governance signers, 3-of-5
    gkeys2 = [AugSchemeMPL.key_gen(bytes([40 + i]) * 32) for i in range(5)]  # keyset after a rekey, 2-of-5
    key_of = {bytes(k.get_g1()): k for k in gkeys + gkeys2 + [rogue_sk]}
    WT, RT_, RC, SLACK, MAX_BATCH = 2, 3, 5, 10, 2   # spacing, rekey spacing, clawback window, slack, batch cap
    MAX_CREDIT = max_credit                    # immutable cap on any |credit limit| (2**63-1 = effectively uncapped)
    gcfg = [WT, RT_, RC, SLACK, MAX_BATCH]
    GCFG_HASH = Program.to(gcfg).get_tree_hash()
    funding = Program.to(1)  # anyone-can-spend, simulator only

    def inner(a_id, pk, expiry, bal, floor=FLOOR, ceil=CEIL):
        return amod.curry(amod.get_tree_hash(), config, a_id, pk, floor, ceil, expiry, bal)

    def full_puzzle(a_id, inner_puzzle):
        return st.puzzle_for_singleton(a_id, inner_puzzle)

    def acct_inner(a):
        return inner(a.id, a.pk, a.expiry, a.balance, a.floor, a.ceil)

    def peer_tuple(a, balance=None):
        return [a.id, a.pk, a.floor, a.ceil, a.expiry, a.balance if balance is None else balance]

    costs, last_ok = {}, []
    async with sim_and_client(defaults=constants) as (sim, client):
        for _ in range(14):
            await sim.farm_block(funding.get_tree_hash())
        funds = [r.coin for r in await client.get_coin_records_by_puzzle_hash(
            funding.get_tree_hash(), include_spent_coins=False)]
        assert len(funds) >= 14
        fund_iter = iter(funds)

        # governance singleton: launched first; its launcher id is part of the community identity
        gfund = next(fund_iter)
        gov_id = st.generate_launcher_coin(gfund, ONE).name()
        gpks = [bytes(k.get_g1()) for k in gkeys]
        g_inner0 = gmod.curry(gmod.get_tree_hash(), gcfg, gpks, 3, [[], [], [], []])
        gconds, gls = st.launch_conditions_and_coinsol(gfund, g_inner0, [], ONE)
        gconds.append(Program.to([51, funding.get_tree_hash(), int(gfund.amount) - 1]))
        await client.push_tx(SpendBundle([make_spend(gfund, funding, Program.to(gconds)), gls], G2Element()))
        await sim.farm_block()
        gov = Gov(gov_id, Coin(gov_id, st.puzzle_for_singleton(gov_id, g_inner0).get_tree_hash(), ONE),
                  st.lineage_proof_for_coinsol(gls), gpks, 3, [])
        GOV = [gov_id, gmod.get_tree_hash(), GCFG_HASH, MAX_CREDIT]
        ticket_puzzle = tmod.curry(tmod.get_tree_hash(), st.SINGLETON_MOD_HASH,
                                   st.SINGLETON_LAUNCHER_HASH, GOV, amod.get_tree_hash(), UPDATE_HASH)
        T = ticket_puzzle.get_tree_hash()
        config = Program.to([st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH, T, GOV, UPDATE_HASH])

        async def push(spends, sigs=(), ok=True, expect=None, label=""):
            sig = AugSchemeMPL.aggregate(list(sigs)) if sigs else G2Element()
            bundle = SpendBundle(spends, sig)
            status, error = await client.push_tx(bundle)
            if ok:
                assert error is None and status.name == "SUCCESS", (label, status, error)
                item = sim.mempool_manager.get_mempool_item(bundle.name())
                if item is not None:
                    costs.setdefault(" ".join(label.split()[:2]) or "(funding)", int(item.cost))
                last_ok.append(bundle)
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

        # ---- governance helpers -----------------------------------------------------
        def gov_inner():
            return gmod.curry(gmod.get_tree_hash(), gcfg, gov.pks, gov.m, gov_st())

        def gov_full():
            return st.puzzle_for_singleton(gov.id, gov_inner())

        def gov_st():
            return [gov.pending, gov.root, gov.delegate, gov.freezer]

        def gov_state():
            return [gov.pks, gov.m, gov_st()]

        def pick(*idx):
            return [gov.pks[i] for i in idx]

        async def mature(n):
            """Wait until the governance coin is old enough for ASSERT_HEIGHT_RELATIVE n."""
            rec = await client.get_coin_record_by_name(gov.coin.name())
            while int(sim.get_height()) < rec.confirmed_block_index + n + 1:
                await farm()

        def gov_spend(action, args, signers, msg_tree, sig_keys=None):
            sol = Program.to([action] + args + [0] * (4 - len(args)))
            cs = make_spend(gov.coin, gov_full(),
                            st.solution_for_singleton(gov.lineage, ONE, sol))
            ks = sig_keys or [key_of[pk] for pk in signers]
            sigs = [sign(gov.coin, k, msg_tree) for k in ks] if msg_tree is not None else []
            return cs, sigs

        async def gov_approve(approvals, mode=None, wait=True):
            if wait:
                await mature(WT)
            signers, sig_keys = pick(*range(gov.m)), None
            if mode == "too-few":
                signers = pick(*range(gov.m - 1))
            elif mode == "too-many":
                signers = pick(*range(gov.m + 1))
            elif mode == "outsider":
                signers = pick(*range(gov.m - 1)) + [bytes(rogue_sk.get_g1())]
            elif mode == "duplicate":
                signers = [gov.pks[0], gov.pks[0]] + pick(*range(1, gov.m - 1))
            elif mode == "out-of-order":
                signers = list(reversed(signers))
            elif mode == "wrong-sig":
                sig_keys = [key_of[pk] for pk in signers[:-1]] + [rogue_sk]
            return gov_spend(0, [signers, approvals], signers, [b"gov/approve", approvals], sig_keys)

        async def advance_gov(cs, pks=UNSET, m=UNSET, pending=UNSET, root=UNSET, delegate=UNSET, freezer=UNSET):
            if pks is not UNSET:
                gov.pks = pks
            if m is not UNSET:
                gov.m = m
            if pending is not UNSET:
                gov.pending = pending
            if root is not UNSET:
                gov.root = root
            if delegate is not UNSET:
                gov.delegate = delegate
            if freezer is not UNSET:
                gov.freezer = freezer
            gov.lineage = st.lineage_proof_for_coinsol(cs)
            gov.coin = Coin(gov.coin.name(), gov_full().get_tree_hash(), ONE)
            rec = await client.get_coin_record_by_name(gov.coin.name())
            assert rec is not None and not rec.spent

        async def new_ticket():
            fund = next(fund_iter)
            cond = Program.to([[51, T, 1], [51, funding.get_tree_hash(), int(fund.amount) - 1]])
            await push([make_spend(fund, funding, cond)])
            await farm()
            return Coin(fund.name(), T, ONE)

        # ---- enrollment -------------------------------------------------------------
        ENROLL_EXPECT = {
            "no-launch": {"ASSERT_ANNOUNCE_CONSUMED_FAILED"},
            "nonzero": {"ASSERT_ANNOUNCE_CONSUMED_FAILED"},
            "tampered-params": {"ASSERT_ANNOUNCE_CONSUMED_FAILED", "MESSAGE_NOT_SENT_OR_RECEIVED"},
            "no-governance": {"MESSAGE_NOT_SENT_OR_RECEIVED"},
            "stale-gov-state": {"MESSAGE_NOT_SENT_OR_RECEIVED"},
            "too-few": {"GENERATOR_RUNTIME_ERROR"}, "too-many": {"GENERATOR_RUNTIME_ERROR"},
            "outsider": {"GENERATOR_RUNTIME_ERROR"}, "duplicate": {"GENERATOR_RUNTIME_ERROR"},
            "out-of-order": {"GENERATOR_RUNTIME_ERROR"},
            "wrong-sig": {"BAD_AGGREGATE_SIGNATURE"},
        }

        async def enroll(name, sk, expiry=FAR, attack=None, ticket=None):
            ticket = ticket or await new_ticket()
            pk = bytes(sk.get_g1())
            zero_bal = 1 if attack == "nonzero" else 0
            _, ls0 = st.launch_conditions_and_coinsol(ticket, inner(b"", pk, expiry, 0), [], ONE)
            a_id = ls0.coin.name()
            genesis = inner(a_id, pk, expiry, zero_bal)
            _, launcher_spend = st.launch_conditions_and_coinsol(ticket, genesis, [], ONE)
            floor_spent = -150 if attack == "tampered-params" else FLOOR
            gstate = [gov.pks, gov.m + 1, gov_st()] if attack == "stale-gov-state" else gov_state()
            sol = [ticket.parent_coin_info, pk, floor_spent, CEIL, expiry, gstate]
            spends = [make_spend(ticket, ticket_puzzle, Program.to(sol))]
            if attack != "no-launch":
                spends.append(launcher_spend)
            sigs, gcs = [], None
            if attack != "no-governance":
                msg = Program.to([b"mc/enroll/v3", a_id, pk, FLOOR, CEIL, expiry]).get_tree_hash()
                mode = attack if attack in ("too-few", "too-many", "outsider", "duplicate",
                                            "out-of-order", "wrong-sig") else None
                gcs, sigs = await gov_approve([msg], mode)
                spends.insert(0, gcs)
            ok = attack is None
            await push(spends, sigs, ok=ok, label=f"enroll {name} {attack}",
                       expect=ENROLL_EXPECT.get(attack))
            print("PASS enrollment", name, attack or "valid")
            if ok:
                await farm()
                await advance_gov(gcs)
                coin = Coin(a_id, full_puzzle(a_id, genesis).get_tree_hash(), ONE)
                rec = await client.get_coin_record_by_name(coin.name())
                assert rec is not None and not rec.spent
                return Acct(a_id, sk, coin, st.lineage_proof_for_coinsol(launcher_spend),
                            ticket.parent_coin_info, expiry)
            return ticket

        # attacks on enrollment (each leaves its ticket unspent, so reuse one)
        t = await new_ticket()
        for atk in ["no-launch", "nonzero", "tampered-params", "no-governance", "stale-gov-state",
                    "too-few", "too-many", "outsider", "duplicate", "out-of-order", "wrong-sig"]:
            await enroll("x", keys[1], attack=atk, ticket=t)

        alice = await enroll("alice", keys[1], ticket=t)
        # a spent ticket cannot mint a second member
        reuse_gcs, reuse_sigs = await gov_approve([b"\x00" * 32])
        await push([reuse_gcs, make_spend(t, ticket_puzzle, Program.to(
            [t.parent_coin_info, bytes(keys[2].get_g1()), FLOOR, CEIL, FAR, gov_state()]))],
                   reuse_sigs, ok=False, label="ticket reuse")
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

        async def advance(a, cs, delta=0, expiry=None, limits=None):
            a.balance += delta
            if limits is not None:
                a.floor, a.ceil = limits
            if expiry is not None:
                a.expiry = expiry
            a.lineage = st.lineage_proof_for_coinsol(cs)
            a.coin = Coin(a.coin.name(), full_puzzle(a.id, acct_inner(a)).get_tree_hash(), ONE)
            rec = await client.get_coin_record_by_name(a.coin.name())
            assert rec is not None and not rec.spent

        def build(payer, payee, amount, attack=None):
            d, ds = side(payer, 0, amount, payee,
                         signer=gkeys[0] if attack == "wrong-key" else None)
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

        async def renew(a, new_expiry, mode=None, state=None):
            msg = Program.to([b"mc/renew/v3", a.id, a.expiry, new_expiry]).get_tree_hash()
            sol = [2, 0, [umod, 0, new_expiry, state or gov_state()], a.tparent]
            cs = make_spend(a.coin, full_puzzle(a.id, acct_inner(a)),
                            st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
            if mode == "no-governance":
                return [cs], []
            gcs, gsigs = await gov_approve([msg], mode)
            return [gcs, cs], gsigs

        spends, sigs = await renew(erin, int(sim.get_height()) + 1000, "no-governance")
        await push(spends, sigs, ok=False, expect=MSG, label="renew-bad")
        spends, sigs = await renew(erin, int(sim.get_height()) + 1000, "outsider")
        await push(spends, sigs, ok=False, expect=RT, label="renew-bad")
        print("PASS renewal rejected without governance approval")
        new_expiry = int(sim.get_height()) + 1000
        spends, sigs = await renew(erin, new_expiry)
        await push(spends, sigs, label="renew")
        await farm()
        await advance_gov(spends[0])
        await advance(erin, spends[1], 0, new_expiry)
        print("PASS renewal with governance approval")
        await trade(erin, alice, 3)
        assert sum(x.balance for x in accounts) == 0
        print("PASS stateless multilateral settlement:", [x.balance for x in accounts])

        # ======================= adversarial review (trust model) =======================
        print("--- adversarial review ---")
        PUZ = {"ASSERT_MY_PUZZLEHASH_FAILED"}  # local check; no longer relies on peers pinning

        # X1: genuine code, inner ID claims a REAL member's ID (so ancestry check passes with
        # the real member's TPARENT) but the singleton launcher is the attacker's, +100 balance.
        xfund = next(fund_iter)
        xl = st.generate_launcher_coin(xfund, ONE).name()
        x_inner = inner(alice.id, bytes(rogue_sk.get_g1()), FAR, 100)
        xconds, xls = st.launch_conditions_and_coinsol(xfund, x_inner, [], ONE)
        xconds.append(Program.to([51, funding.get_tree_hash(), int(xfund.amount) - 1]))
        await push([make_spend(xfund, funding, Program.to(xconds)), xls])
        await farm()
        x_full = full_puzzle(xl, x_inner)
        x_coin = Coin(xl, x_full.get_tree_hash(), ONE)
        x_peer = [alice.id, bytes(rogue_sk.get_g1()), FLOOR, CEIL, FAR, 100]
        for payee, pid_view, label in [(bob, x_peer, "claimed-state"), (bob, peer_tuple(alice), "real-alice-state")]:
            sol = [0, 5, peer_tuple(payee), alice.tparent]
            xcs = make_spend(x_coin, x_full, st.solution_for_singleton(
                st.lineage_proof_for_coinsol(xls), ONE, Program.to(sol)))
            xsig = sign(x_coin, rogue_sk, [b"mc/v3", alice.id, payee.id, 5])
            ccs = make_spend(payee.coin, full_puzzle(payee.id, acct_inner(payee)),
                             st.solution_for_singleton(payee.lineage, ONE,
                                                       Program.to([1, 5, pid_view, payee.tparent])))
            csig = sign(payee.coin, payee.sk, [b"mc/v3", alice.id, payee.id, 5])
            await push([xcs, ccs], [xsig, csig], ok=False, expect=PUZ, label="X1 " + label)
            print("PASS X1 inner-ID/launcher mismatch cannot trade:", label)

        # X2: ancestry proof of the wrong length (domain-separation / boundary-shift probe)
        for tp, label in [(alice.tparent + b"\x00", "33-byte"), (alice.tparent[:-1], "31-byte"), (b"", "empty")]:
            d, ds = side(alice, 0, 5, charlie, tparent=tp)
            c, cs_ = side(charlie, 1, 5, alice)
            await push([d, c], [ds, cs_], ok=False, expect={"GENERATOR_RUNTIME_ERROR"}, label="X2 " + label)
            print("PASS X2 wrong-length ancestry proof rejected:", label)

        # X3: both sides debit / both sides credit
        for role, label in [(0, "both-debit"), (1, "both-credit")]:
            a_, as_ = side(alice, role, 5, charlie)
            c_, cs2 = side(charlie, role, 5, alice)
            await push([a_, c_], [as_, cs2], ok=False, expect=MSG, label="X3 " + label)
            print("PASS X3", label, "rejected")

        # X4: amount edge cases and non-canonical encodings
        for amt, label in [(2 ** 63, "2^63"), (2 ** 64 + 5, "2^64+5"), (-(2 ** 63), "-2^63")]:
            await trade(alice, charlie, amt, "amount-" + label, RT)
        d, ds = side(alice, 0, 5, charlie)
        c, cs_ = side(charlie, 1, b"\x00\x05", alice)
        await push([d, c], [ds, cs_], ok=False, expect=MSG, label="X4 noncanonical")
        print("PASS X4 non-canonical amount encoding on one side rejected")

        # X5: governance approval for ticket A cannot be used by ticket B
        t_a, t_b = await new_ticket(), await new_ticket()
        pk6 = bytes(keys[6].get_g1())

        def enroll_parts(ticket):
            _, ls0 = st.launch_conditions_and_coinsol(ticket, inner(b"", pk6, FAR, 0), [], ONE)
            i = ls0.coin.name()
            _, ls1 = st.launch_conditions_and_coinsol(ticket, inner(i, pk6, FAR, 0), [], ONE)
            ts = make_spend(ticket, ticket_puzzle, Program.to(
                [ticket.parent_coin_info, pk6, FLOOR, CEIL, FAR, gov_state()]))
            return i, ls1, ts
        ia, lsa, tsa = enroll_parts(t_a)
        ib, lsb, tsb = enroll_parts(t_b)
        msg_a = Program.to([b"mc/enroll/v3", ia, pk6, FLOOR, CEIL, FAR]).get_tree_hash()
        gcs, gsigs = await gov_approve([msg_a])
        await push([gcs, tsb, lsb], gsigs, ok=False, expect=MSG, label="X5 approval-replay")
        print("PASS X5 approval for ticket A cannot enroll via ticket B")

        # X6: replay a previously accepted bundle
        await push(list(last_ok[-3].coin_spends), [], ok=False, label="X6 replay")
        print("PASS X6 replay of an accepted bundle rejected")

        # X7: governance powers and limits. M-of-N signers CAN freeze any account immediately
        # (approve a renewal to a past expiry) and re-enable it, but cannot move balances.
        d, ds = side(charlie, 0, 1, alice, signer=gkeys[0])
        c, cs_ = side(alice, 1, 1, charlie)
        await push([d, c], [ds, cs_], ok=False, expect={"BAD_AGGREGATE_SIGNATURE"}, label="X7 gov-key-debit")
        print("PASS X7a governance keys cannot debit an account without the owner's key")
        before = charlie.balance
        spends, sigs = await renew(charlie, 1)
        await push(spends, sigs, label="X7 freeze")
        await farm()
        await advance_gov(spends[0])
        await advance(charlie, spends[1], 0, 1)
        assert charlie.balance == before
        await trade(charlie, alice, 1, "frozen-payer", {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED"})
        await trade(alice, charlie, 1, "frozen-payee", {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED"})
        spends, sigs = await renew(charlie, FAR, "no-governance")
        await push(spends, sigs, ok=False, expect=MSG, label="X7 self-unfreeze")
        print("PASS X7b governance froze charlie (balance untouched); owner cannot self-unfreeze")
        spends, sigs = await renew(charlie, FAR)
        await push(spends, sigs, label="X7 unfreeze")
        await farm()
        await advance_gov(spends[0])
        await advance(charlie, spends[1], 0, FAR)
        await trade(charlie, alice, 1)
        assert sum(x.balance for x in accounts) == 0
        print("PASS X7c governance re-enabled charlie; conservation holds", [x.balance for x in accounts])

        # ======================= credit limits and enrollment safeguards =======================
        print("--- credit limits ---")

        async def set_limits(a, new_floor, new_ceil, mode=None):
            msg = Program.to([b"mc/limits/v3", a.id, a.floor, a.ceil, new_floor, new_ceil]).get_tree_hash()
            sol = [2, 0, [umod, 1, [new_floor, new_ceil], gov_state()], a.tparent]
            cs = make_spend(a.coin, full_puzzle(a.id, acct_inner(a)),
                            st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
            if mode == "no-governance":
                return [cs], []
            gcs, gsigs = await gov_approve([msg], mode)
            return [gcs, cs], gsigs

        # L1: a payment that would cross dave's floor is rejected, then governance widens the limits
        assert dave.balance > -100
        big = dave.balance + 100 + 1                      # one past dave's floor of -100
        await trade(dave, bob, big, "past-floor-before-raise", RT)
        spends, sigs = await set_limits(dave, -150, 150)
        await push(spends, sigs, label="L1 raise")
        await farm()
        await advance_gov(spends[0])
        await advance(dave, spends[1], 0, None, (-150, 150))
        await trade(dave, bob, big)                       # now within the raised floor
        assert dave.balance < -100
        print("PASS L1 governance raised dave's limits; the previously rejected payment now settles", dave.balance)

        # L2: cap, containment and sign rules
        for label, nf, nc, expect in [
            ("above-cap-floor", -(MAX_CREDIT + 1), 150, RT), ("above-cap-ceil", -150, MAX_CREDIT + 1, RT),
            ("excludes-balance-floor", dave.balance + 1, 150, RT),   # floor above current balance
            ("excludes-balance-ceil", -150, dave.balance - 1, RT),
            ("positive-floor", 1, 150, RT), ("negative-ceil", -150, -1, RT),
        ]:
            spends, sigs = await set_limits(dave, nf, nc)
            await push(spends, sigs, ok=False, expect=expect, label="L2 " + label)
            print("PASS L2 limit change rejected:", label)
        for mode, expect in [("no-governance", MSG), ("too-few", RT), ("wrong-sig", {"BAD_AGGREGATE_SIGNATURE"})]:
            spends, sigs = await set_limits(dave, -120, 120, mode)
            await push(spends, sigs, ok=False, expect=expect, label="L2 " + mode)
            print("PASS L2 limit change without valid governance rejected:", mode)

        # L3: governance can tighten limits down to the balance, but never past it
        tight = (min(dave.balance, 0), max(dave.balance, 0))
        spends, sigs = await set_limits(dave, *tight)
        await push(spends, sigs, label="L3 tighten")
        await farm()
        await advance_gov(spends[0])
        await advance(dave, spends[1], 0, None, tight)
        await trade(dave, alice, 1, "tightened-no-room", RT)
        await trade(alice, dave, 1)                       # moving toward zero is still allowed
        print("PASS L3 limits tightened to the balance; payments away from it blocked, toward it allowed")

        # L4: enrollment safeguards (hard cap on credit; batch cap per governance spend)
        for label, fl, cl in [("floor-over-cap", -(MAX_CREDIT + 1), 100), ("ceil-over-cap", -100, MAX_CREDIT + 1)]:
            tk = await new_ticket()
            pkx = bytes(keys[6].get_g1())
            _, l0 = st.launch_conditions_and_coinsol(tk, inner(b"", pkx, FAR, 0, fl, cl), [], ONE)
            xid = l0.coin.name()
            _, lx = st.launch_conditions_and_coinsol(tk, inner(xid, pkx, FAR, 0, fl, cl), [], ONE)
            ts = make_spend(tk, ticket_puzzle, Program.to([tk.parent_coin_info, pkx, fl, cl, FAR, gov_state()]))
            m_ = Program.to([b"mc/enroll/v3", xid, pkx, fl, cl, FAR]).get_tree_hash()
            gcs, gsigs = await gov_approve([m_])
            await push([gcs, ts, lx], gsigs, ok=False, expect=RT, label="L4 " + label)
            print("PASS L4 enrollment above MAX_CREDIT rejected:", label)
        many = [bytes(32) for _ in range(MAX_BATCH + 1)]
        gcs, gsigs = await gov_approve(many)
        await push([gcs], gsigs, ok=False, expect=RT, label="L4 batch-cap")
        gcs, gsigs = await gov_approve([])
        await push([gcs], gsigs, ok=False, expect=RT, label="L4 empty-batch")
        print(f"PASS L4 governance spend with {MAX_BATCH + 1} approvals (cap {MAX_BATCH}) or none rejected")
        assert sum(x.balance for x in accounts) == 0

        # ======================= the update delegation boundary =======================
        print("--- update delegation ---")
        # U1: the update program must hash to UPDATE_HASH. A fake program (even one with governance's
        # real approval attached) cannot be substituted, so it cannot rewrite state or balance.
        evil = Program.to((1, [[73, 1], [51, inner(alice.id, alice.pk, FAR, 999).get_tree_hash(), 1]]))
        msg = Program.to([b"mc/renew/v3", alice.id, alice.expiry, FAR + 1]).get_tree_hash()
        gcs, gsigs = await gov_approve([msg])
        bad = make_spend(alice.coin, full_puzzle(alice.id, acct_inner(alice)),
                         st.solution_for_singleton(alice.lineage, ONE, Program.to(
                             [2, 0, [evil, 0, FAR + 1, gov_state()], alice.tparent])))
        await push([gcs, bad], gsigs, ok=False, expect=RT, label="U1 fake-update-program")
        print("PASS U1 a substituted update program (balance forgery attempt) is rejected")
        # U2: unknown operation; U3: the real program but governance state/op mismatching the approval
        for label, op, arg, st_, expect in [
            ("unknown-op", 7, 1, gov_state(), RT),
            ("op-mismatch", 1, [-100, 100], gov_state(), MSG),   # approval was for a renewal
        ]:
            gcs, gsigs = await gov_approve([msg])
            bad = make_spend(alice.coin, full_puzzle(alice.id, acct_inner(alice)),
                             st.solution_for_singleton(alice.lineage, ONE, Program.to(
                                 [2, 0, [umod, op, arg, st_], alice.tparent])))
            await push([gcs, bad], gsigs, ok=False, expect=expect, label="U2 " + label)
            print("PASS U2 update rejected:", label)

        # ======================= governance protocol tests =======================
        print("--- governance ---")
        APPROVE_EXPECT = {"ASSERT_HEIGHT_RELATIVE_FAILED", "PENDING"}

        # G1: approvals are rate-limited (relative timelock since the last governance action)
        spends, sigs = await renew(dave, FAR + 1)
        await push(spends, sigs, label="G1 approve")
        await farm()
        await advance_gov(spends[0])
        await advance(dave, spends[1], 0, FAR + 1)
        d_msg = Program.to([b"mc/renew/v3", bob.id, bob.expiry, FAR + 1]).get_tree_hash()
        gcs, gsigs = await gov_approve([d_msg], wait=False)
        bob_cs = make_spend(bob.coin, full_puzzle(bob.id, acct_inner(bob)),
                            st.solution_for_singleton(bob.lineage, ONE, Program.to(
                                [2, 0, [umod, 0, FAR + 1, gov_state()], bob.tparent])))
        await push([gcs, bob_cs], gsigs, ok=False, expect=APPROVE_EXPECT, label="G1 too-soon")
        # It is held as PENDING, not included: the governance coin is still unspent next block.
        await farm()
        rec = await client.get_coin_record_by_name(gov.coin.name())
        assert not rec.spent, "approval must not land before the spacing timelock"
        created = rec.confirmed_block_index
        while not rec.spent:                       # ...and it lands once the spacing has passed
            await farm()
            rec = await client.get_coin_record_by_name(gov.coin.name())
            assert int(sim.get_height()) < created + WT + 5
        assert rec.spent_block_index >= created + WT, (rec.spent_block_index, created, WT)
        await advance_gov(gcs)
        await advance(bob, bob_cs, 0, FAR + 1)
        print(f"PASS G1 approval was held back until the spacing timelock (created {created}, "
              f"spent {rec.spent_block_index}, WT={WT})")

        # G2: rekey. Invalid keysets, bad signer sets and a backdated NOW are rejected.
        # (A future-dated NOW is merely held back and can only lengthen the clawback window.)
        new_pks = [bytes(k.get_g1()) for k in gkeys2]
        old_state = gov_state()
        await mature(RT_)
        now = int(sim.get_height())
        signers = pick(0, 1, 2)
        dup_pks = [new_pks[0], new_pks[0]] + new_pks[2:]
        for label, npks, nm, nnow, sg, expect in [
            ("duplicate-keys", dup_pks, 2, now, signers, RT),
            ("threshold-zero", new_pks, 0, now, signers, RT),
            ("threshold>n", new_pks, 6, now, signers, RT),
            ("short-key", new_pks[:4] + [b"x" * 10], 2, now, signers, RT),
            ("too-few-signers", new_pks, 2, now, pick(0, 1), RT),
            ("now-too-old", new_pks, 2, now - 20, signers, {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED", "IMPOSSIBLE_HEIGHT_ABSOLUTE_CONSTRAINTS"}),
        ]:
            cs, sigs = gov_spend(1, [sg, npks, nm, nnow], sg, [b"gov/rekey", npks, nm, nnow])
            await push([cs], sigs, ok=False, expect=expect, label="G2 " + label)
            print("PASS G2 rekey rejected:", label)

        # G3: clawback. Start a malicious rekey, cancel it, show completion is then impossible.
        attacker_pks = [bytes(AugSchemeMPL.key_gen(bytes([60 + i]) * 32).get_g1()) for i in range(5)]
        now = int(sim.get_height())
        cs, sigs = gov_spend(1, [signers, attacker_pks, 1, now], signers, [b"gov/rekey", attacker_pks, 1, now])
        await push([cs], sigs, label="gov rekey-start")
        await farm()
        await advance_gov(cs, pending=[attacker_pks, 1, now + RC])
        cs2, sigs2 = gov_spend(1, [signers, new_pks, 2, now], signers, [b"gov/rekey", new_pks, 2, now])
        await push([cs2], sigs2, ok=False, expect=RT, label="G3 second-rekey-while-pending")
        print("PASS G3a a second rekey while one is pending is rejected")
        cs3, _ = gov_spend(3, [], [], None)
        await push([cs3], [], ok=False, expect={"ASSERT_HEIGHT_ABSOLUTE_FAILED", "PENDING"}, label="G3 complete-early")
        print("PASS G3b completion before the clawback window is rejected")
        cb, cbsigs = gov_spend(2, [signers], signers, [b"gov/clawback", gov.pending])
        bad_cb, bad_sigs = gov_spend(2, [pick(0, 1)], pick(0, 1), [b"gov/clawback", gov.pending])
        await push([bad_cb], bad_sigs, ok=False, expect=RT, label="G3 clawback-too-few")
        await push([cb], cbsigs, label="gov clawback")
        await farm()
        await advance_gov(cb, pending=[])
        while int(sim.get_height()) < now + RC + 1:
            await farm()
        cs3, _ = gov_spend(3, [], [], None)
        await push([cs3], [], ok=False, expect=RT, label="G3 complete-after-clawback")
        print("PASS G3c clawback cancelled the rekey; completion now impossible")

        # G4: honest rekey to the new keyset, completed by anyone after the window
        await mature(RT_)
        now = int(sim.get_height())
        cs, sigs = gov_spend(1, [signers, new_pks, 2, now], signers, [b"gov/rekey", new_pks, 2, now])
        await push([cs], sigs, label="gov rekey-start")
        await farm()
        await advance_gov(cs, pending=[new_pks, 2, now + RC])
        while int(sim.get_height()) < now + RC:
            await farm()
        cs, _ = gov_spend(3, [], [], None)
        await push([cs], [], label="gov complete")
        await farm()
        await advance_gov(cs, pks=new_pks, m=2, pending=[])
        print("PASS G4 rekey completed by anyone after the window:", "2-of-5 new keyset active")

        # old keys are dead; the stale governance state is rejected; new keys work
        spends, sigs = await renew(bob, FAR + 1, "outsider")
        await push(spends, sigs, ok=False, expect=RT, label="G4 outsider")
        await mature(WT)
        old_signers = [bytes(k.get_g1()) for k in gkeys[:3]]
        approvals = [Program.to([b"mc/renew/v3", bob.id, bob.expiry, FAR + 1]).get_tree_hash()]
        ocs, osigs = gov_spend(0, [old_signers, approvals], old_signers, [b"gov/approve", approvals])
        await push([ocs], osigs, ok=False, expect=RT, label="G4 old-keys")
        print("PASS G4 old keyset can no longer approve")
        spends, sigs = await renew(bob, FAR + 1, state=old_state)
        await push(spends, sigs, ok=False, expect=MSG, label="G4 stale-state")
        print("PASS G4 account rejects approval pinned to the pre-rekey governance state")
        spends, sigs = await renew(bob, FAR + 1)
        await push(spends, sigs, label="G4 renew-new-keys")
        await farm()
        await advance_gov(spends[0])
        await advance(bob, spends[1], 0, FAR + 1)
        print("PASS G4 new 2-of-5 keyset approves a renewal")
        assert sum(x.balance for x in accounts) == 0

        # ======================= pre-authorized controlled spends (model 3) =======================
        print("--- pre-authorized controlled spends ---")
        import hashlib

        def lh(x):
            return hashlib.sha256(b"\x01" + x).digest()

        def nh(a, b):
            return hashlib.sha256(b"\x02" + a + b).digest()

        def build_tree(leaves):
            levels = [leaves]
            while len(levels[-1]) > 1:
                cur, nxt = levels[-1], []
                for i in range(0, len(cur), 2):
                    nxt.append(nh(cur[i], cur[i + 1]) if i + 1 < len(cur) else cur[i])
                levels.append(nxt)

            def proof(idx):
                out = []
                for lvl in levels[:-1]:
                    sib = idx ^ 1
                    if sib < len(lvl):
                        out.append([1 if sib < idx else 0, lvl[sib]])
                    idx //= 2
                return out
            return levels[-1][0], proof

        dk = AugSchemeMPL.key_gen(bytes([70]) * 32)      # delegate: may only assign pre-minted slots
        fk = AugSchemeMPL.key_gen(bytes([71]) * 32)      # freezer: may only shorten an expiry
        dpk, fpk = bytes(dk.get_g1()), bytes(fk.get_g1())
        key_of[dpk], key_of[fpk] = dk, fk

        def upd_spend(a, op, arg):
            return make_spend(a.coin, full_puzzle(a.id, acct_inner(a)),
                              st.solution_for_singleton(a.lineage, ONE, Program.to(
                                  [2, 0, [umod, op, arg, gov_state()], a.tparent])))

        renewals = [(erin, erin.expiry + 500), (dave, dave.expiry + 500), (charlie, charlie.expiry + 500)]
        r_msgs = [Program.to([b"mc/renew/v3", a.id, a.expiry, ne]).get_tree_hash() for a, ne in renewals]
        slot_tickets = [await new_ticket() for _ in range(2)]
        slot_ids = [st.generate_launcher_coin(tk, ONE).name() for tk in slot_tickets]

        def s_leaf(i):
            return lh(Program.to([b"slot", slot_ids[i], FLOOR, CEIL, FAR]).get_tree_hash())
        root, proof = build_tree([lh(m) for m in r_msgs] + [s_leaf(0), s_leaf(1)])

        def set_auth_spend(new_root, new_delegate, new_freezer, signers_override=None, keys_override=None):
            signers = signers_override or pick(*range(gov.m))
            msg = [b"gov/set-auth", new_root, new_delegate, new_freezer]
            cs, _ = gov_spend(4, [signers, new_root, new_delegate, new_freezer], signers, None)
            ks = keys_override or [key_of[pk] for pk in signers]
            return cs, [sign(gov.coin, k, msg) for k in ks]

        # The offline quorum signs ONE message: the root, the delegate key and the freeze key.
        # The delegate cannot install itself (it is not a quorum signer).
        cs, sigs = set_auth_spend(root, dpk, fpk, signers_override=[dpk, fpk], keys_override=[dk, fk])
        await push([cs], sigs, ok=False, expect=RT, label="M0 delegate-cannot-set-auth")
        cs, sigs = set_auth_spend(root, dpk, fpk)
        await push([cs], sigs, label="gov set-auth")
        await farm()
        await advance_gov(cs, root=root, delegate=dpk, freezer=fpk)
        print("PASS M0 the quorum installed root + delegate + freezer; the delegate and freezer cannot")

        # M1: anyone executes pre-authorized renewals. There is NO signature anywhere in the bundle.
        entries = [[r_msgs[0], proof(0)], [r_msgs[1], proof(1)]]
        exec_cs, _ = gov_spend(5, [entries], [], None)
        e_cs, d_cs = upd_spend(erin, 0, renewals[0][1]), upd_spend(dave, 0, renewals[1][1])
        await push([exec_cs, e_cs, d_cs], [], label="M1 execute")
        await farm()
        await advance_gov(exec_cs)
        await advance(erin, e_cs, 0, renewals[0][1])
        await advance(dave, d_cs, 0, renewals[1][1])
        print("PASS M1 two pre-authorized renewals executed with no signatures:", erin.expiry, dave.expiry)
        exec_cs, _ = gov_spend(5, [[[r_msgs[0], proof(0)]]], [], None)
        await push([exec_cs, upd_spend(erin, 0, renewals[0][1])], [], ok=False, expect=MSG, label="M1 replay")
        print("PASS M1b replaying a used pre-authorization is rejected (it binds the OLD expiry)")
        bogus = Program.to(b"not authorized").get_tree_hash()
        for label, ents in [("not-in-tree", [[bogus, proof(0)]]),
                            ("proof-of-another-leaf", [[r_msgs[2], proof(0)]]),
                            ("empty-proof", [[r_msgs[2], []]]),
                            ("over-batch-cap", [[r_msgs[i % 3], proof(i % 3)] for i in range(MAX_BATCH + 1)])]:
            exec_cs, _ = gov_spend(5, [ents], [], None)
            await push([exec_cs], [], ok=False, expect=RT, label="M1 " + label)
            print("PASS M1c execution rejected:", label)

        # M2: the delegate assigns pre-minted slots to member keys. It cannot change a slot's terms.
        new_pk = bytes(keys[6].get_g1())

        def slot_bundle(i, pk, floor=FLOOR, ceil=CEIL, expiry=FAR, signer=None):
            ticket = slot_tickets[i]
            ents = [[slot_ids[i], floor, ceil, expiry, pk, proof(3 + i)]]
            cs, _ = gov_spend(6, [ents], [], None)
            sig = sign(gov.coin, signer or dk, [b"gov/slots", ents])
            genesis = inner(slot_ids[i], pk, expiry, 0, floor, ceil)
            _, ls = st.launch_conditions_and_coinsol(ticket, genesis, [], ONE)
            ts = make_spend(ticket, ticket_puzzle, Program.to(
                [ticket.parent_coin_info, pk, floor, ceil, expiry, gov_state()]))
            return [cs, ts, ls], [sig], genesis, ls

        for label, kw, expect in [
            ("changed-floor", dict(floor=-50), RT), ("changed-ceiling", dict(ceil=50), RT),
            ("changed-expiry", dict(expiry=FAR + 1), RT), ("short-pk", dict(pk=b"x" * 10), RT),
            ("not-the-delegate", dict(signer=rogue_sk), {"BAD_AGGREGATE_SIGNATURE"}),
        ]:
            args = dict(pk=new_pk)
            args.update(kw)
            spends, sigs, _, _ = slot_bundle(0, **args)
            await push(spends, sigs, ok=False, expect=expect, label="M2 " + label)
            print("PASS M2 slot assignment rejected:", label)
        spends, sigs, genesis, ls = slot_bundle(0, new_pk)
        await push(spends, sigs, label="M2 slot-enroll")
        await farm()
        await advance_gov(spends[0])
        frank = Acct(slot_ids[0], keys[6], Coin(slot_ids[0], full_puzzle(slot_ids[0], genesis).get_tree_hash(), ONE),
                     st.lineage_proof_for_coinsol(ls), slot_tickets[0].parent_coin_info, FAR)
        accounts.append(frank)
        rec = await client.get_coin_record_by_name(frank.coin.name())
        assert rec is not None and not rec.spent
        print("PASS M2 the delegate assigned slot 0 to a new member key, with the quorum's exact terms")
        spends, sigs, _, _ = slot_bundle(0, bytes(keys[7].get_g1()))
        await push(spends, sigs, ok=False, label="M2 slot-reuse")
        print("PASS M2 the same slot cannot enroll a second member (its ticket coin is spent)")
        cs, _ = gov_spend(0, [[dpk], [bytes(32)]], [], None)
        await push([cs], [sign(gov.coin, dk, [b"gov/approve", [bytes(32)]])], ok=False, expect=RT,
                   label="M2 delegate-approve")
        cs, _ = gov_spend(1, [[dpk], [new_pk], 1, int(sim.get_height())], [], None)
        await push([cs], [sign(gov.coin, dk, [b"gov/rekey", [new_pk], 1, int(sim.get_height())])], ok=False,
                   expect=RT, label="M2 delegate-rekey")
        print("PASS M2 the delegate cannot use quorum actions (approve, rekey)")

        # M3: the freeze key can only shorten an expiry
        fent = [[charlie.id, charlie.expiry]]
        f_cs, _ = gov_spend(7, [fent], [], None)
        c_up = upd_spend(charlie, 2, 0)
        await push([f_cs, c_up], [sign(gov.coin, rogue_sk, [b"gov/freeze", fent])], ok=False,
                   expect={"BAD_AGGREGATE_SIGNATURE"}, label="M3 not-the-freezer")
        stale = [[charlie.id, charlie.expiry + 1]]
        s_cs, _ = gov_spend(7, [stale], [], None)
        await push([s_cs, c_up], [sign(gov.coin, fk, [b"gov/freeze", stale])], ok=False, expect=MSG,
                   label="M3 stale-expiry")
        before = charlie.balance
        await push([f_cs, c_up], [sign(gov.coin, fk, [b"gov/freeze", fent])], label="M3 freeze")
        await farm()
        await advance_gov(f_cs)
        await advance(charlie, c_up, 0, 1)
        assert charlie.balance == before
        await trade(charlie, alice, 1, "frozen-by-freezer", {"ASSERT_BEFORE_HEIGHT_ABSOLUTE_FAILED"})
        print("PASS M3 the freeze key froze charlie (balance untouched)")
        exec_cs, _ = gov_spend(5, [[[r_msgs[2], proof(2)]]], [], None)
        await push([exec_cs, upd_spend(charlie, 0, renewals[2][1])], [], ok=False, expect=MSG, label="M3 unfreeze-by-stale-leaf")
        print("PASS M3 a pre-authorized renewal cannot undo a freeze (it binds the pre-freeze expiry)")
        spends, sigs = await renew(charlie, FAR)      # an explicit quorum decision unfreezes
        await push(spends, sigs, label="M3 quorum-unfreeze")
        await farm()
        await advance_gov(spends[0])
        await advance(charlie, spends[1], 0, FAR)
        await trade(charlie, alice, 1)
        print("PASS M3 only the quorum unfreezes")

        # M4: revocation is immediate (no spacing) and removes every limited authority at once
        cs, sigs = set_auth_spend([], [], [])
        await push([cs], sigs, label="gov revoke")
        await farm()
        await advance_gov(cs, root=[], delegate=[], freezer=[])
        spends, sigs, _, _ = slot_bundle(1, new_pk)
        await push(spends, sigs, ok=False, expect=RT, label="M4 slots-after-revoke")
        f2, _ = gov_spend(7, [[[alice.id, alice.expiry]]], [], None)
        await push([f2], [sign(gov.coin, fk, [b"gov/freeze", [[alice.id, alice.expiry]]])], ok=False, expect=RT,
                   label="M4 freeze-after-revoke")
        e2, _ = gov_spend(5, [[[r_msgs[0], proof(0)]]], [], None)
        await push([e2], [], ok=False, expect=RT, label="M4 execute-after-revoke")
        print("PASS M4 revocation took effect immediately: delegate, freezer and the root are all dead")
        assert sum(x.balance for x in accounts) == 0

        # ======================= pre-signed halves (Offer-style payments) =======================
        print("--- pre-signed halves ---")
        # The payee signs the credit half now (a payment request); the payer completes it later. Nobody
        # needs a debit power over someone else's account, so administered payments are not required.
        c_half, c_sig = side(alice, 1, 3, charlie)
        for _ in range(3):
            await farm()
        d_half, d_sig = side(charlie, 0, 3, alice)
        await push([d_half, c_half], [d_sig, c_sig], label="O1 offer")
        await farm()
        await settle(charlie, alice, 3, (d_half, c_half))
        print("PASS O1 payee-pre-signed credit half completed by the payer 3 blocks later", [x.balance for x in accounts])
        # The half is bound to the payee's current coin: once the payee moves, the stale half is dead.
        c_half, c_sig = side(alice, 1, 3, charlie)
        await trade(alice, bob, 1)
        d_half, d_sig = side(charlie, 0, 3, alice)
        await push([d_half, c_half], [d_sig, c_sig], ok=False, label="O2 stale-half")
        print("PASS O2 a pre-signed half is invalidated when the payee's coin moves")
        # A half cannot be completed with a different amount or a different payer.
        c_half, c_sig = side(alice, 1, 3, charlie)
        d_half, d_sig = side(charlie, 0, 4, alice)
        await push([d_half, c_half], [d_sig, c_sig], ok=False, expect=MSG, label="O3 amount-swap")
        d_half, d_sig = side(bob, 0, 3, alice)
        await push([d_half, c_half], [d_sig, c_sig], ok=False, expect=MSG, label="O3 payer-swap")
        print("PASS O3 a pre-signed half cannot be completed with another amount or payer")

        if MAX_CREDIT > 10 ** 6:
            print("--- uncapped profile ---")
            top = 2 ** 63 - 1
            for acct in (bob, dave):
                spends, sigs = await set_limits(acct, -top, top)
                await push(spends, sigs, label="U set-extreme-limits")
                await farm()
                await advance_gov(spends[0])
                await advance(acct, spends[1], 0, None, (-top, top))
            await trade(dave, bob, 2 ** 61)
            await trade(bob, dave, 2 ** 62)
            print("PASS uncapped: limits of +/-(2^63-1) accepted and payments of 2^61..2^62 settle", [x.balance for x in accounts])
            assert sum(x.balance for x in accounts) == 0

        print("BUNDLE COST (mempool item cost):")
        for k, v in costs.items():
            print(f"   {k:28s} {v:>12,}")


def test_community_consensus():
    asyncio.run(main())


def test_community_uncapped_profile():
    """MAX_CREDIT = 2**63-1: the Komunitin-compatible profile with no credit cap."""
    asyncio.run(main(max_credit=2 ** 63 - 1))


if __name__ == "__main__":
    import sys
    asyncio.run(main(max_credit=2 ** 63 - 1 if "--uncapped" in sys.argv else 200))
