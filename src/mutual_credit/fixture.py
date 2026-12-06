"""Reusable SpendSim fixture: one or more independent communities in a single simulator.

Used by the inter-community tests. (The older single-community test keeps its own inline helpers.)
Keys and funding here are for the simulator only.
"""
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from chia._tests.util.spend_sim import sim_and_client
from chia.types.blockchain_format.coin import Coin
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from chia_rs import AugSchemeMPL, G2Element, SpendBundle
from chia_rs.sized_ints import uint64

from .harness import compile_puzzle, sim_constants

ONE = uint64(1)
FAR = 10_000_000


class Env:
    def __init__(self, sim, client, constants, n_funds=24):
        self.sim, self.client, self.constants = sim, client, constants
        self.funding = Program.to(1)  # anyone-can-spend, simulator only
        self.funds = []
        self.n_funds = n_funds
        self.costs = {}

    async def start(self):
        for _ in range(self.n_funds):
            await self.sim.farm_block(self.funding.get_tree_hash())
        recs = await self.client.get_coin_records_by_puzzle_hash(
            self.funding.get_tree_hash(), include_spent_coins=False)
        self.funds = iter([r.coin for r in recs])

    def fund(self):
        return next(self.funds)

    async def farm(self, n=1):
        for _ in range(n):
            await self.sim.farm_block()

    def sign(self, coin, key, msg_tree):
        return AugSchemeMPL.sign(
            key, Program.to(msg_tree).get_tree_hash() + coin.name()
            + self.constants.AGG_SIG_ME_ADDITIONAL_DATA)

    async def push(self, spends, sigs=(), ok=True, expect=None, label=""):
        sig = AugSchemeMPL.aggregate(list(sigs)) if sigs else G2Element()
        bundle = SpendBundle(spends, sig)
        status, error = await self.client.push_tx(bundle)
        if ok:
            assert error is None and status.name == "SUCCESS", (label, status, error)
            item = self.sim.mempool_manager.get_mempool_item(bundle.name())
            if item is not None:
                self.costs[label] = int(item.cost)
            return None
        assert status.name != "SUCCESS", (label, "attack was accepted")
        name = error.name if error else status.name
        print("   rejected:", name)
        if expect:
            assert name in expect, (label, name, expect)
        return name


@asynccontextmanager
async def environment(n_funds=24):
    constants = sim_constants()
    async with sim_and_client(defaults=constants) as (sim, client):
        env = Env(sim, client, constants, n_funds)
        await env.start()
        yield env


@dataclass
class Acct:
    id: bytes
    sk: object
    coin: Coin
    lineage: object
    tparent: bytes
    expiry: int
    floor: int
    ceil: int
    balance: int = 0

    @property
    def pk(self):
        return bytes(self.sk.get_g1())


@dataclass
class Gov:
    id: bytes
    coin: Coin
    lineage: object
    pks: list
    m: int = 3
    state: list = field(default_factory=lambda: [[], [], [], []])


class Community:
    """A complete community: governance singleton, enrollment ticket, accounts."""
    WT, RT, RC, SLACK, MAX_BATCH = 2, 3, 5, 10, 2

    def __init__(self, env, seed, max_credit=10 ** 6):
        self.env, self.max_credit = env, max_credit
        self.amod = compile_puzzle("community/account.clsp")
        self.tmod = compile_puzzle("community/ticket.clsp")
        self.umod = compile_puzzle("community/updates.clsp")
        self.gmod = compile_puzzle("community/governance.clsp")
        self.gkeys = [AugSchemeMPL.key_gen(bytes([seed + i]) * 32) for i in range(5)]
        self.key_of = {bytes(k.get_g1()): k for k in self.gkeys}
        self.gcfg = [self.WT, self.RT, self.RC, self.SLACK, self.MAX_BATCH]

    async def setup(self):
        env = self.env
        fund = env.fund()
        gid = st.generate_launcher_coin(fund, ONE).name()
        pks = [bytes(k.get_g1()) for k in self.gkeys]
        g0 = self.gmod.curry(self.gmod.get_tree_hash(), self.gcfg, pks, 3, [[], [], [], []])
        conds, ls = st.launch_conditions_and_coinsol(fund, g0, [], ONE)
        conds.append(Program.to([51, env.funding.get_tree_hash(), int(fund.amount) - 1]))
        await env.push([make_spend(fund, env.funding, Program.to(conds)), ls], label="gov launch")
        await env.farm()
        self.gov = Gov(gid, Coin(gid, st.puzzle_for_singleton(gid, g0).get_tree_hash(), ONE),
                       st.lineage_proof_for_coinsol(ls), pks)
        self.GOV = [gid, self.gmod.get_tree_hash(), Program.to(self.gcfg).get_tree_hash(), self.max_credit]
        self.UPDATE_HASH = self.umod.get_tree_hash()
        self.ticket_puzzle = self.tmod.curry(
            self.tmod.get_tree_hash(), st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH,
            self.GOV, self.amod.get_tree_hash(), self.UPDATE_HASH)
        self.T = self.ticket_puzzle.get_tree_hash()
        self.config = Program.to([st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH, self.T,
                                  self.GOV, self.UPDATE_HASH])
        return self

    # ---- puzzles -------------------------------------------------------------------
    def inner(self, a_id, pk, expiry, bal, floor, ceil):
        return self.amod.curry(self.amod.get_tree_hash(), self.config, a_id, pk, floor, ceil, expiry, bal)

    def acct_inner(self, a):
        return self.inner(a.id, a.pk, a.expiry, a.balance, a.floor, a.ceil)

    def full(self, a):
        return st.puzzle_for_singleton(a.id, self.acct_inner(a))

    def gov_state(self):
        return [self.gov.pks, self.gov.m, self.gov.state]

    # ---- governance ----------------------------------------------------------------
    async def mature(self, n):
        rec = await self.env.client.get_coin_record_by_name(self.gov.coin.name())
        while int(self.env.sim.get_height()) < rec.confirmed_block_index + n + 1:
            await self.env.farm()

    async def approve(self, messages):
        """Quorum approval (action 0) of messages; returns (governance spend, signatures)."""
        await self.mature(self.WT)
        signers = self.gov.pks[:self.gov.m]
        gov_full = st.puzzle_for_singleton(
            self.gov.id, self.gmod.curry(self.gmod.get_tree_hash(), self.gcfg, self.gov.pks, self.gov.m, self.gov.state))
        cs = make_spend(self.gov.coin, gov_full, st.solution_for_singleton(
            self.gov.lineage, ONE, Program.to([0, signers, messages, 0, 0])))
        sigs = [self.env.sign(self.gov.coin, self.key_of[pk], [b"gov/approve", messages]) for pk in signers]
        return cs, sigs

    async def advance_gov(self, cs):
        self.gov.lineage = st.lineage_proof_for_coinsol(cs)
        gfull = st.puzzle_for_singleton(
            self.gov.id, self.gmod.curry(self.gmod.get_tree_hash(), self.gcfg, self.gov.pks, self.gov.m, self.gov.state))
        self.gov.coin = Coin(self.gov.coin.name(), gfull.get_tree_hash(), ONE)
        rec = await self.env.client.get_coin_record_by_name(self.gov.coin.name())
        assert rec is not None and not rec.spent

    # ---- enrollment ----------------------------------------------------------------
    async def new_ticket(self):
        env = self.env
        fund = env.fund()
        cond = Program.to([[51, self.T, 1], [51, env.funding.get_tree_hash(), int(fund.amount) - 1]])
        await env.push([make_spend(fund, env.funding, cond)], label="ticket")
        await env.farm()
        return Coin(fund.name(), self.T, ONE)

    async def enroll(self, sk, floor, ceil, expiry=FAR, label="enroll"):
        ticket = await self.new_ticket()
        pk = bytes(sk.get_g1())
        aid = st.generate_launcher_coin(ticket, ONE).name()
        genesis = self.inner(aid, pk, expiry, 0, floor, ceil)
        _, ls = st.launch_conditions_and_coinsol(ticket, genesis, [], ONE)
        ts = make_spend(ticket, self.ticket_puzzle, Program.to(
            [ticket.parent_coin_info, pk, floor, ceil, expiry, self.gov_state()]))
        msg = Program.to([b"mc/enroll/v3", aid, pk, floor, ceil, expiry]).get_tree_hash()
        gcs, sigs = await self.approve([msg])
        await self.env.push([gcs, ts, ls], sigs, label=label)
        await self.env.farm()
        await self.advance_gov(gcs)
        a = Acct(aid, sk, Coin(aid, st.puzzle_for_singleton(aid, genesis).get_tree_hash(), ONE),
                 st.lineage_proof_for_coinsol(ls), ticket.parent_coin_info, expiry, floor, ceil)
        rec = await self.env.client.get_coin_record_by_name(a.coin.name())
        assert rec is not None and not rec.spent
        return a

    # ---- payments ------------------------------------------------------------------
    def peer_tuple(self, p):
        return [p.id, p.pk, p.floor, p.ceil, p.expiry, p.balance]

    def half(self, a, role, amount, peer, link=None, sig_link=None, signer=None):
        """One signed half of a payment. role 0 = debit (a pays peer), 1 = credit (a is paid by peer).
        With `link` (a coin id) this is a LINKED leg: it must be spent in the same block as that coin."""
        payer, payee = (a, peer) if role == 0 else (peer, a)
        msg_tree = [b"mc/v3", payer.id, payee.id, amount]
        msg = Program.to(msg_tree).get_tree_hash()
        key = signer or a.sk
        if link is None:
            sol = [role, amount, self.peer_tuple(peer), a.tparent]
            sig = self.env.sign(a.coin, key, msg_tree)
        else:
            sol = [2, 0, [self.umod, 3, [role, amount, self.peer_tuple(peer), link], []], a.tparent]
            sig = self.env.sign(a.coin, key, [msg, link if sig_link is None else sig_link])
        cs = make_spend(a.coin, self.full(a), st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
        return cs, sig

    async def advance(self, a, cs, delta):
        a.balance += delta
        a.lineage = st.lineage_proof_for_coinsol(cs)
        a.coin = Coin(a.coin.name(), self.full(a).get_tree_hash(), ONE)
        rec = await self.env.client.get_coin_record_by_name(a.coin.name())
        assert rec is not None and not rec.spent

    # ---- owner-signed updates (no governance) --------------------------------------
    def owner_update(self, a, op, arg, msg_tree, signer=None):
        sol = [2, 0, [self.umod, op, arg, []], a.tparent]
        cs = make_spend(a.coin, self.full(a), st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
        return cs, self.env.sign(a.coin, signer or a.sk, msg_tree)

    async def pay(self, payer, payee, amount, label="pay"):
        d, ds = self.half(payer, 0, amount, payee)
        c, cs_ = self.half(payee, 1, amount, payer)
        await self.env.push([d, c], [ds, cs_], label=label)
        await self.env.farm()
        await self.advance(payer, d, -amount)
        await self.advance(payee, c, +amount)

    # ---- governance: pre-authorised batches ---------------------------------------------
    def _gov_full(self):
        return st.puzzle_for_singleton(
            self.gov.id, self.gmod.curry(self.gmod.get_tree_hash(), self.gcfg, self.gov.pks, self.gov.m, self.gov.state))

    def gov_spend(self, action, args):
        args = list(args) + [0] * (4 - len(args))
        return make_spend(self.gov.coin, self._gov_full(), st.solution_for_singleton(
            self.gov.lineage, ONE, Program.to([action] + args)))

    async def set_auth(self, root, delegate=(), freezer=(), label="set-auth"):
        """The offline quorum installs a root (and optional delegate/freezer keys): one signature set."""
        signers = self.gov.pks[:self.gov.m]
        root = root if root else []
        delegate = bytes(delegate) if delegate else []
        freezer = bytes(freezer) if freezer else []
        cs = self.gov_spend(4, [signers, root, delegate, freezer])
        sigs = [self.env.sign(self.gov.coin, self.key_of[pk], [b"gov/set-auth", root, delegate, freezer])
                for pk in signers]
        await self.env.push([cs], sigs, label=label)
        await self.env.farm()
        self.gov.state = [self.gov.state[0], root, delegate, freezer]
        await self.advance_gov(cs)

    def execute_spend(self, entries):
        """Anyone can run pre-authorised approvals: entries = [(message, proof), ...]. No signature."""
        return self.gov_spend(5, [[[m, p] for m, p in entries]])

    def gov_update_spend(self, a, op, arg):
        """Account spend that consumes a governance approval (renew / limits / freeze)."""
        sol = [2, 0, [self.umod, op, arg, self.gov_state()], a.tparent]
        return make_spend(a.coin, self.full(a), st.solution_for_singleton(a.lineage, ONE, Program.to(sol)))
