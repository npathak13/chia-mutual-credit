"""A real Chia DataLayer store, run in SpendSim, anchoring a Merkle root of economic records on chain.

Uses Chia's own DataLayer pieces: the store singleton from chia.wallet.db_wallet.db_wallet_puzzles (a singleton whose
inner layer holds the root, updated with a -24 metadata-update condition) and the off-chain chia.data_layer DataStore
(Merkle tree, proofs of inclusion). What is NOT here: a full node, the DataLayer service/RPC, subscriptions, mirrors and
file servers; those need a running node.

Authenticity of records does not rest on this store (see docs/how-it-works.md, "Records and DataLayer"): records carry their parties' signatures. The store
provides an ordered, publicly verifiable commitment to which records existed at which root.
"""
from typing import List

from chia.types.blockchain_format.coin import Coin
from chia.types.blockchain_format.program import Program
from chia.types.coin_spend import make_spend
from chia.wallet.db_wallet.db_wallet_puzzles import (
    ACS_MU, ACS_MU_PH, create_host_fullpuz, create_host_layer_puzzle, launch_solution_to_singleton_info)
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from chia.wallet.puzzles.p2_delegated_puzzle_or_hidden_puzzle import (
    DEFAULT_HIDDEN_PUZZLE_HASH, calculate_synthetic_secret_key, puzzle_for_pk, solution_for_conditions)
from chia_rs import AugSchemeMPL
from chia_rs.sized_bytes import bytes32
from chia_rs.sized_ints import uint64

ONE = uint64(1)
EMPTY_ROOT = bytes32(b"\x00" * 32)


class DLError(Exception):
    pass


class OnChainStore:
    """The on-chain half of one DataLayer store: a singleton owned by `owner_sk` whose state is a Merkle root."""

    def __init__(self, env, owner_sk):
        self.env, self.sk = env, owner_sk
        self.inner = puzzle_for_pk(owner_sk.get_g1())
        self.launcher_id = None
        self.coin = None
        self.root = None
        self.lineage = None

    async def launch(self, initial_root: bytes32 = EMPTY_ROOT):
        env = self.env
        fund = env.fund()
        launcher_coin = st.generate_launcher_coin(fund, ONE)
        self.launcher_id = launcher_coin.name()
        full = create_host_fullpuz(self.inner, initial_root, self.launcher_id)
        launch_sol = Program.to([full.get_tree_hash(), 1, [initial_root, self.inner.get_tree_hash()]])
        launcher_spend = make_spend(launcher_coin, st.SINGLETON_LAUNCHER, launch_sol)
        announcement = Program.to(launch_sol).get_tree_hash()
        import hashlib
        ann_id = hashlib.sha256(launcher_coin.name() + announcement).digest()
        conds = Program.to([[51, st.SINGLETON_LAUNCHER_HASH, 1], [61, ann_id],
                            [51, env.funding.get_tree_hash(), int(fund.amount) - 1]])
        await env.push([make_spend(fund, env.funding, conds), launcher_spend], label="dl launch")
        await env.farm()
        self.coin = Coin(self.launcher_id, full.get_tree_hash(), ONE)
        self.root, self.lineage = initial_root, st.lineage_proof_for_coinsol(launcher_spend)
        return self

    def _update_spend(self, new_root: bytes32, signer=None):
        host = create_host_fullpuz(self.inner, self.root, self.launcher_id)
        conds = [[51, self.inner.get_tree_hash(), 1, [self.launcher_id, new_root, self.inner.get_tree_hash()]],
                 [-24, ACS_MU, [[(new_root, None), ACS_MU_PH], None]]]
        inner_sol = solution_for_conditions(Program.to(conds))
        sol = Program.to([self.lineage.to_program(), 1, [inner_sol]])
        cs = make_spend(self.coin, host, sol)
        delegated = Program.to((1, conds))
        key = signer or calculate_synthetic_secret_key(self.sk, DEFAULT_HIDDEN_PUZZLE_HASH)
        sig = AugSchemeMPL.sign(key, delegated.get_tree_hash() + self.coin.name()
                                + self.env.constants.AGG_SIG_ME_ADDITIONAL_DATA)
        return cs, sig

    async def update(self, new_root: bytes32, signer=None, ok=True, expect=None, label="dl update"):
        """Publish a new root. Only the owner's key can authorise it."""
        cs, sig = self._update_spend(new_root, signer)
        res = await self.env.push([cs], [sig], ok=ok, expect=expect, label=label)
        if not ok:
            return res
        await self.env.farm()
        self.lineage = st.lineage_proof_for_coinsol(cs)
        self.root = new_root
        self.coin = Coin(self.coin.name(), create_host_fullpuz(self.inner, new_root, self.launcher_id).get_tree_hash(), ONE)
        rec = await self.env.client.get_coin_record_by_name(self.coin.name())
        assert rec is not None and not rec.spent
        return None


async def read_roots(client, launcher_id: bytes32) -> List[bytes32]:
    """What a third party sees: the store's root history, read from chain data alone. Every step is verified: each child
    coin's puzzle hash must equal the DataLayer host puzzle for the root announced in the spend."""
    lrec = await client.get_coin_record_by_name(launcher_id)
    if lrec is None or not lrec.spent:
        raise DLError("unknown store")
    lcs = await client.get_puzzle_and_solution(launcher_id, lrec.spent_block_index)
    try:
        full_hash, _amount, root, inner_hash = launch_solution_to_singleton_info(
            Program.from_bytes(bytes(lcs.solution)))
    except ValueError as e:
        raise DLError(str(e))
    if create_host_fullpuz(inner_hash, root, launcher_id).get_tree_hash_precalc(inner_hash) != full_hash:
        raise DLError("launcher does not describe a DataLayer store")
    roots = [bytes32(root)]
    kids = await client.get_coin_records_by_parent_ids([launcher_id], include_spent_coins=True)
    coin = kids[0].coin
    while True:
        rec = await client.get_coin_record_by_name(coin.name())
        if not rec.spent:
            return roots
        cs = await client.get_puzzle_and_solution(coin.name(), rec.spent_block_index)
        out = Program.from_bytes(bytes(cs.puzzle_reveal)).run(Program.from_bytes(bytes(cs.solution)))
        child = None
        for cond in out.as_iter():
            parts = list(cond.as_iter())
            if parts and parts[0].atom is not None and parts[0].as_int() == 51 and len(parts) >= 4:
                memos = list(parts[3].as_iter())
                if len(memos) == 3 and bytes32(memos[0].as_atom()) == launcher_id:
                    child = (bytes32(memos[1].as_atom()), bytes32(memos[2].as_atom()), bytes32(parts[1].as_atom()))
        if child is None:
            raise DLError("spend carries no root announcement")
        new_root, inner_hash, puzzle_hash = child
        if create_host_fullpuz(inner_hash, new_root, launcher_id).get_tree_hash_precalc(inner_hash) != puzzle_hash:
            raise DLError("announced root does not match the child coin")
        roots.append(new_root)
        kids = await client.get_coin_records_by_parent_ids([coin.name()], include_spent_coins=True)
        if len(kids) != 1 or kids[0].coin.puzzle_hash != create_host_fullpuz(inner_hash, new_root, launcher_id).get_tree_hash_precalc(inner_hash):
            raise DLError("child coin does not match the announced root")
        coin = kids[0].coin
