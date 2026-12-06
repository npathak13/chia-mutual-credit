"""Chain indexer: rebuild an account's state and history from public chain data alone.

Genesis terms (key, limits, expiry) are in the solution of the enrollment ticket spend that created the account's launcher.
Each later spend is replayed from its solution to derive the next state, and EVERY derived state is checked against the actual
child coin's puzzle hash, so a mistaken replay fails loudly instead of reporting a wrong balance. Needs only a full-node style
client (`get_coin_record_by_name`, `get_coin_records_by_parent_ids`, `get_puzzle_and_solution`).
"""
from dataclasses import dataclass, field
from typing import List, Optional

from chia.types.blockchain_format.coin import Coin
from chia.types.blockchain_format.program import Program
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from chia_rs.sized_ints import uint64

ONE = uint64(1)


@dataclass
class Transfer:
    payer: bytes
    payee: bytes
    amount: int
    coin_id: bytes      # the spent coin of the account this entry was read from
    height: int
    linked: bool = False


@dataclass
class AccountState:
    id: bytes
    pk: bytes
    tparent: bytes
    floor: int
    ceil: int
    expiry: int
    balance: int
    coin: Optional[Coin]            # current unspent coin; None once closed
    closed: bool = False
    history: List[Transfer] = field(default_factory=list)
    events: List[str] = field(default_factory=list)   # non-payment changes, in order


class IndexError_(Exception):
    pass


class AccountIndexer:
    def __init__(self, client, community):
        self.client = client
        self.c = community          # needs .inner(id, pk, expiry, bal, floor, ceil), .ticket_puzzle

    def _full_hash(self, st_: AccountState):
        inner = self.c.inner(st_.id, st_.pk, st_.expiry, st_.balance, st_.floor, st_.ceil)
        return st.puzzle_for_singleton(st_.id, inner).get_tree_hash()

    async def _spend(self, coin_id: bytes):
        rec = await self.client.get_coin_record_by_name(coin_id)
        cs = await self.client.get_puzzle_and_solution(coin_id, rec.spent_block_index)
        return rec, Program.from_bytes(bytes(cs.puzzle_reveal)), Program.from_bytes(bytes(cs.solution))

    async def load(self, account_id: bytes) -> AccountState:
        launcher = await self.client.get_coin_record_by_name(account_id)
        if launcher is None or not launcher.spent:
            raise IndexError_("unknown account (launcher not found or not spent)")
        # genesis terms come from the ticket spend that created the launcher
        ticket_rec, t_puz, t_sol = await self._spend(launcher.coin.parent_coin_info)
        if t_puz.get_tree_hash() != self.c.T:
            raise IndexError_("launcher was not created by this community's enrollment ticket")
        args = list(t_sol.as_iter())          # (TPARENT PK FLOOR CEIL EXPIRY GSTATE)
        tparent, pk = args[0].as_atom(), args[1].as_atom()
        floor, ceil, expiry = (args[i].as_int() for i in (2, 3, 4))
        s = AccountState(account_id, pk, tparent, floor, ceil, expiry, 0, None)
        kids = await self.client.get_coin_records_by_parent_ids([account_id], include_spent_coins=True)
        if len(kids) != 1:
            raise IndexError_("launcher has no single eve coin")
        coin = kids[0].coin
        if coin.puzzle_hash != self._full_hash(s):
            raise IndexError_("eve coin does not match the genesis terms")
        while True:
            rec = await self.client.get_coin_record_by_name(coin.name())
            if not rec.spent:
                s.coin = coin
                return s
            _, puz, sol = await self._spend(coin.name())
            inner_sol = list(sol.rest().rest().first().as_iter())    # [ROLE, ARG, PEER, TPARENT]
            role = inner_sol[0].as_int() if inner_sol[0].atom is not None else 0
            before = (s.balance, s.floor, s.ceil, s.expiry)
            height = rec.spent_block_index
            done = self._apply(s, role, inner_sol, coin.name(), height)
            if done:
                s.closed, s.coin = True, None
                return s
            kids = await self.client.get_coin_records_by_parent_ids([coin.name()], include_spent_coins=True)
            if len(kids) != 1 or kids[0].coin.puzzle_hash != self._full_hash(s):
                raise IndexError_(f"replayed state does not match the child coin after spend at height {height}: {before}")
            coin = kids[0].coin

    def _apply(self, s: AccountState, role: int, inner_sol, coin_id, height) -> bool:
        """Update `s` from one spend's solution. Returns True if the account was closed."""
        if role in (0, 1):
            self._pay(s, role, inner_sol[1].as_int(), inner_sol[2], coin_id, height, False)
            return False
        if role != 2:
            raise IndexError_(f"unknown role {role}")
        upd = list(inner_sol[2].as_iter())                   # [UPDATE, OP, ARG, GSTATE]
        op, arg = upd[1].as_int() if upd[1].atom is not None else 0, upd[2]
        if op == 0:
            s.expiry = arg.as_int(); s.events.append(f"renewed to {s.expiry}")
        elif op == 1:
            s.floor, s.ceil = (x.as_int() for x in arg.as_iter()); s.events.append(f"limits set by governance to {(s.floor, s.ceil)}")
        elif op == 2:
            s.expiry = 1; s.events.append("frozen")
        elif op == 3:
            a = list(arg.as_iter())                          # [ROLE, AMOUNT, PEER, LINK]
            self._pay(s, a[0].as_int() if a[0].atom is not None else 0, a[1].as_int(), a[2], coin_id, height, True)
        elif op == 4:
            s.floor, s.ceil = (x.as_int() for x in arg.as_iter()); s.events.append(f"limits tightened by owner to {(s.floor, s.ceil)}")
        elif op == 5:
            s.events.append("closed"); return True
        else:
            raise IndexError_(f"unknown update op {op}")
        return False

    def _pay(self, s, role, amount, peer, coin_id, height, linked):
        peer_id = list(peer.as_iter())[0].as_atom()
        payer, payee = (s.id, peer_id) if role == 0 else (peer_id, s.id)
        s.balance += -amount if role == 0 else amount
        s.history.append(Transfer(payer, payee, amount, coin_id, height, linked))
