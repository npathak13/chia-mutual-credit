"""Immediate threshold raise (the prefarm's 'lock level increase')."""
import asyncio

from mutual_credit.fixture import Community, environment

RT = {"GENERATOR_RUNTIME_ERROR"}
BAD = {"BAD_AGGREGATE_SIGNATURE"}


async def main():
    async with environment() as env:
        C = await Community(env, seed=20).setup()
        pks = C.gov.pks

        def raise_spend(signers, new_threshold, keys=None):
            cs = C.gov_spend(8, [signers])
            ks = keys or [C.key_of[pk] for pk in signers]
            return cs, [env.sign(C.gov.coin, k, [b"gov/raise", new_threshold]) for k in ks]

        assert C.gov.m == 3
        # THRESHOLD signers are not enough, and more than THRESHOLD+1 is not accepted
        for label, signers, expect in [("too-few (3 of 4 needed)", pks[:3], RT), ("too-many", pks[:5], RT)]:
            cs, sigs = raise_spend(signers, 4)
            await env.push([cs], sigs, ok=False, expect=expect, label="R " + label)
            print("PASS raise rejected:", label)
        cs, sigs = raise_spend(pks[:4], 4, keys=[C.key_of[pks[0]], C.key_of[pks[1]], C.key_of[pks[2]], C.key_of[pks[0]]])  # 4th signature by the wrong key
        await env.push([cs], sigs, ok=False, expect=BAD, label="R wrong-sig")
        print("PASS raise rejected: one of the four signatures is not valid")

        # start a rekey with the current threshold (3 of 5), then raise: the pending rekey is cancelled
        new_pks = [bytes(k.get_g1()) for k in C.gkeys[::-1]]
        now = int(env.sim.get_height())
        await C.mature(C.RT)
        signers = pks[:3]
        cs = C.gov_spend(1, [signers, new_pks, 3, now])
        sigs = [env.sign(C.gov.coin, C.key_of[pk], [b"gov/rekey", new_pks, 3, now]) for pk in signers]
        await env.push([cs], sigs, label="rekey-start")
        await env.farm()
        C.gov.state = [[new_pks, 3, now + C.RC], [], [], []]
        await C.advance_gov(cs)
        assert C.gov.state[0] != []
        cs, sigs = raise_spend(pks[:4], 4)
        await env.push([cs], sigs, label="raise")
        await env.farm()
        C.gov.m, C.gov.state = 4, [[], [], [], []]
        await C.advance_gov(cs)
        print("PASS four keys raised the threshold 3 -> 4 immediately and cancelled the pending rekey")

        # the old threshold no longer suffices for ordinary governance; the new one does
        msg = bytes(range(32))
        old = C.gov_spend(0, [pks[:3], [msg]])
        osigs = [env.sign(C.gov.coin, C.key_of[pk], [b"gov/approve", [msg]]) for pk in pks[:3]]
        await C.mature(C.WT)
        await env.push([old], osigs, ok=False, expect=RT, label="R old-threshold")
        print("PASS three signers no longer suffice after the raise")
        # cannot raise past the number of keys: raise to 5, then 6 is refused
        cs, sigs = raise_spend(pks[:5], 5)
        await env.push([cs], sigs, label="raise-5")
        await env.farm()
        C.gov.m = 5
        await C.advance_gov(cs)
        cs, sigs = raise_spend(pks[:5], 6)
        await env.push([cs], sigs, ok=False, expect=RT, label="R past-n")
        print("PASS the threshold cannot be raised above the number of keys (5 of 5 is the ceiling)")


def test_threshold_raise():
    asyncio.run(main())


if __name__ == "__main__":
    asyncio.run(main())
