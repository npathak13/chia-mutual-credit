"""Consensus integration tests. Uses the same SDK interfaces as v1."""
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
from mutual_credit.harness import compile_puzzle, sim_constants

ONE = uint64(1)
ROOT = Path(__file__).resolve().parent
@dataclass
class State:
    id: bytes
    coin: Coin
    lineage: object
    inner: object
    sk: object = None
    balance: int = 0

async def main():
    amod, cmod = compile_puzzle('community/account.clsp'), compile_puzzle('community/community.clsp')
    constants = sim_constants()
    keys = [AugSchemeMPL.key_gen(bytes([i])*32) for i in range(1,6)]
    admin = keys[0]
    funding = Program.to(1)
    async with sim_and_client(defaults=constants) as (sim, client):
        for _ in range(5): await sim.farm_block(funding.get_tree_hash())
        funds = [r.coin for r in await client.get_coin_records_by_puzzle_hash(
            funding.get_tree_hash(), include_spent_coins=False)]
        assert len(funds) >= 5
        cid = st.generate_launcher_coin(funds[0], ONE).name()
        config = Program.to([st.SINGLETON_MOD_HASH, st.SINGLETON_LAUNCHER_HASH,
            cid, cmod.get_tree_hash(), bytes(admin.get_g1()), amod.get_tree_hash()])
        roster = []
        accounts = []
        def ci(rs): return cmod.curry(cmod.get_tree_hash(), config, rs)
        def ai(id, sk, balance):
            return amod.curry(amod.get_tree_hash(), config, id, bytes(sk.get_g1()), -100, 100, balance)
        def full(id, inner): return st.puzzle_for_singleton(id, inner)
        def launch(fund, inner, sk=None):
            id = st.generate_launcher_coin(fund, ONE).name()
            conditions, ls = st.launch_conditions_and_coinsol(fund, inner, [], ONE)
            conditions.append(Program.to([51, funding.get_tree_hash(), int(fund.amount)-1]))
            state = State(id, Coin(id, full(id,inner).get_tree_hash(), ONE),
                st.lineage_proof_for_coinsol(ls), inner, sk)
            return state, [make_spend(fund,funding,Program.to(conditions)), ls]
        async def submit(spends, sigs=(), ok=True):
            sig = AugSchemeMPL.aggregate(list(sigs)) if sigs else G2Element()
            status,error = await client.push_tx(SpendBundle(spends,sig))
            if ok:
                assert error is None and status.name == 'SUCCESS', (status,error)
                await sim.farm_block()
            else:
                assert status.name != 'SUCCESS', (status,error)
                print('   rejected:', error.name if error else status.name)
        def spend(state, sol):
            return make_spend(state.coin, full(state.id,state.inner),
                st.solution_for_singleton(state.lineage,ONE,Program.to(sol)))
        def sign(state, msg, key=None):
            return AugSchemeMPL.sign(key or state.sk, Program.to(msg).get_tree_hash() +
                state.coin.name() + constants.AGG_SIG_ME_ADDITIONAL_DATA)
        async def advance(state, cs, inner):
            state.lineage = st.lineage_proof_for_coinsol(cs)
            state.coin = Coin(state.coin.name(),full(state.id,inner).get_tree_hash(),ONE)
            state.inner = inner
            rec = await client.get_coin_record_by_name(state.coin.name())
            assert rec is not None and not rec.spent
        community, ls = launch(funds[0],ci(roster),admin)
        await submit(ls)
        async def enroll(i, attack=None):
            nonlocal roster
            fund, sk = funds[i], keys[i]
            id = st.generate_launcher_coin(fund,ONE).name()
            pk = bytes(sk.get_g1())
            a, ls = launch(fund, ai(id,sk,1 if attack=='nonzero' else 0),sk)
            cs = spend(community,[1,fund.name(),pk,-100,100,0])
            sig = sign(community,[b'mc/enroll/v2',id,pk,-100,100],keys[4] if attack=='wrong-admin' else admin)
            await submit([cs]+([] if attack=='no-launch' else ls),[sig],ok=attack is None)
            if attack is None:
                roster = [[id,pk,-100,100]] + roster
                await advance(community,cs,ci(roster))
                accounts.append(a)
                rec = await client.get_coin_record_by_name(a.coin.name())
                assert rec is not None and not rec.spent
            print('PASS enrollment',i,attack or 'valid')
        await enroll(1,'no-launch')
        await enroll(1,'nonzero')
        await enroll(1,'wrong-admin')
        await enroll(1)
        await enroll(2)
        await enroll(3)
        # A genuine singleton with the same account code but no membership.
        outsider_id = st.generate_launcher_coin(funds[4],ONE).name()
        outsider, ls = launch(funds[4],ai(outsider_id,keys[4],0),keys[4])
        await submit(ls)
        async def trade(a,b,amount,attack=None):
            cc = spend(community,[0,a.id,b.id,amount,a.balance,b.balance+(attack=='wrong-state')])
            rs = [] if attack=='wrong-roster' else roster
            da = spend(a,[0,amount,rs]); cb = spend(b,[1,amount+(attack=='mismatch'),roster])
            ds = sign(a,[b'mc/v2',cid,a.id,0,amount,rs],keys[4] if attack=='wrong-key' else None)
            bs = sign(b,[b'mc/v2',cid,b.id,1,amount+(attack=='mismatch'),roster])
            spends,sigs = [cc,da,cb],[ds,bs]
            if attack=='no-community': spends=[da,cb]
            if attack=='debit-only': spends,sigs=[cc,da],[ds]
            if attack=='credit-only': spends,sigs=[cc,cb],[bs]
            await submit(spends,sigs,ok=attack is None)
            if attack is None:
                await advance(community,cc,ci(roster))
                for state,delta,cs in [(a,-amount,da),(b,amount,cb)]:
                    state.balance += delta
                    await advance(state,cs,ai(state.id,state.sk,state.balance))
                assert sum(x.balance for x in accounts)==0
            print('PASS trade',attack or amount,[x.balance for x in accounts])
        a,b,c = accounts
        await trade(b,a,30)
        bob_coin = b.coin.name()
        await trade(a,c,20)
        assert [x.balance for x in accounts]==[10,-30,20]
        assert b.coin.name()==bob_coin
        for attack in ['no-community','debit-only','credit-only','mismatch','wrong-key','wrong-state','wrong-roster']:
            await trade(a,c,5,attack)
        await trade(a,outsider,5,'unregistered')
        await trade(a,a,5,'self-payment')
        await trade(a,c,81,'ceiling')
        await trade(b,a,71,'floor')
        await trade(a,c,0,'zero')
        await trade(a,c,-1,'negative')
        await trade(a,c,80)
        assert [x.balance for x in accounts]==[-70,-30,100]
        print('PASS multilateral settlement; Bob did not spend during Alice -> Charlie')

if __name__=='__main__': asyncio.run(main())


def test_community_consensus():
    asyncio.run(main())
