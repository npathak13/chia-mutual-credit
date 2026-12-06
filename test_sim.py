"""Run with Python 3.11/3.12 and a current chia-blockchain source checkout installed."""
import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import dataclass
from chia_rs import AugSchemeMPL, G2Element, SpendBundle
from chia_rs.sized_ints import uint32, uint64
from chia.types.blockchain_format.program import Program
from chia.types.blockchain_format.coin import Coin
from chia.types.coin_spend import make_spend
from chia.consensus.default_constants import DEFAULT_CONSTANTS
from chia._tests.util.spend_sim import sim_and_client
from chia.wallet.puzzles import singleton_top_layer_v1_1 as st
from clvm_tools_rs import compile_clvm

ONE = uint64(1)

@dataclass
class Account:
    side: int
    balance: int
    coin: Coin
    launcher_id: bytes
    lineage: object
    sk: object

async def main():
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / 'account.hex'
        compile_clvm(str(Path(__file__).with_name('account.clsp')), str(out), [])
        mod = Program.from_bytes(bytes.fromhex(out.read_text()))
    # Activate fork-dependent conditions on the lightweight test chain.
    overrides = {name: uint32(0) for name in (
        'HARD_FORK_HEIGHT', 'SOFT_FORK6_HEIGHT', 'SOFT_FORK7_HEIGHT',
        'SOFT_FORK8_HEIGHT', 'SOFT_FORK9_HEIGHT', 'HARD_FORK2_HEIGHT',
    ) if hasattr(DEFAULT_CONSTANTS, name)}
    constants = DEFAULT_CONSTANTS.replace(**overrides)
    keys = [AugSchemeMPL.key_gen(bytes([i])*32) for i in (1, 2)]
    funding = Program.to(1)  # anyone-can-spend, simulator only
    async with sim_and_client(defaults=constants) as (sim, client):
        await sim.farm_block(funding.get_tree_hash())
        await sim.farm_block(funding.get_tree_hash())
        funds = [r.coin for r in await client.get_coin_records_by_puzzle_hash(
            funding.get_tree_hash(), include_spent_coins=False)]
        assert len(funds) >= 2
        funds = funds[:2]
        ids = [st.generate_launcher_coin(c, ONE).name() for c in funds]
        config = Program.to([st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH,
                             *ids, *[bytes(k.get_g1()) for k in keys], -100, 100, -100, 100])
        def inner(side, balance):
            return mod.curry(mod.get_tree_hash(), config, side, balance)
        def full(side, balance):
            return st.puzzle_for_singleton(ids[side], inner(side, balance))
        async def submit(spends, signature=G2Element(), ok=True):
            status, error = await client.push_tx(SpendBundle(spends, signature))
            if ok:
                assert error is None and status.name == 'SUCCESS', (status, error)
                await sim.farm_block()
            else:
                assert status.name != 'SUCCESS', (status, error)
            return error
        accounts = []
        launch_spends = []
        for side, fund in enumerate(funds):
            conditions, launch = st.launch_conditions_and_coinsol(fund, inner(side, 0), [], ONE)
            # Return change to the test funding puzzle instead of burning rewards.
            conditions.append(Program.to([51, funding.get_tree_hash(), int(fund.amount)-1]))
            launch_spends.extend([make_spend(fund, funding, Program.to(conditions)), launch])
            accounts.append(Account(side, 0, Coin(ids[side], full(side, 0).get_tree_hash(), ONE),
                                    ids[side], st.lineage_proof_for_coinsol(launch), keys[side]))
        await submit(launch_spends)
        def spend(a, role, amount, peer_balance, signer=None):
            peer = accounts[1-a.side]
            message = Program.to([b'mutual-credit/v1',
                peer.launcher_id if role else a.launcher_id,
                a.launcher_id if role else peer.launcher_id, amount]).get_tree_hash()
            sol = st.solution_for_singleton(a.lineage, ONE, Program.to([role, amount, peer_balance]))
            cs = make_spend(a.coin, full(a.side, a.balance), sol)
            sig = AugSchemeMPL.sign(a.sk if signer is None else signer,
                                   message + a.coin.name() + constants.AGG_SIG_ME_ADDITIONAL_DATA)
            return cs, sig
        async def trade(sender, amount, expected, attack=None):
            a, b = accounts[sender], accounts[1-sender]
            debit, ds = spend(a, 0, amount, b.balance,
                              keys[1-sender] if attack == 'wrong-key' else None)
            credit, cs = spend(b, 1, amount + (1 if attack == 'mismatch' else 0),
                               a.balance + (1 if attack == 'wrong-peer-state' else 0))
            spends = [debit] if attack == 'debit-only' else ([credit] if attack == 'credit-only' else [debit, credit])
            sig = AugSchemeMPL.aggregate([ds, cs]) if len(spends)==2 else (cs if attack == 'credit-only' else ds)
            await submit(spends, sig, ok=expected)
            if expected:
                for acc, change, old_spend in [(a,-amount,debit),(b,amount,credit)]:
                    acc.balance += change
                    acc.lineage = st.lineage_proof_for_coinsol(old_spend)
                    acc.coin = Coin(acc.coin.name(), full(acc.side, acc.balance).get_tree_hash(), ONE)
                    rec = await client.get_coin_record_by_name(acc.coin.name())
                    assert rec is not None and not rec.spent
                assert sum(x.balance for x in accounts) == 0
            print('PASS', attack or f'{sender=} {amount=}', [x.balance for x in accounts])
        await trade(0, 30, True)
        for attack in ['debit-only','credit-only','mismatch','wrong-key','wrong-peer-state']:
            await trade(0, 5, False, attack)
        await trade(0, 71, False)  # below floor / above ceiling
        await trade(0, 0, False)
        await trade(0, -1, False)
        await trade(1, 20, True)
        await trade(0, 90, True)  # exactly at boundary
        await trade(0, 1, False)

if __name__ == '__main__':
    asyncio.run(main())
