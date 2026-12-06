from random import Random

from mutual_credit.policy import AccountStats, Attestation, attested, clamp_limits, fixed, tiers, turnover

MAX = 200


def check(policy, stats):
    floor, ceil = policy(stats, MAX)
    assert -MAX <= floor <= 0 <= ceil <= MAX
    assert floor <= stats.balance <= ceil, "a policy may never exclude the current balance"
    return floor, ceil


def test_invariants_hold_for_arbitrary_inputs():
    rng = Random(7)
    pols = [fixed(), fixed(-500, 500), tiers([(0, 10), (50, 50), (500, 300)]), turnover(2.0),
            attested(turnover(), bonus=500, penalty=500)]
    for _ in range(3000):
        atts = tuple(Attestation(b"k", rng.choice(["fulfilled", "disputed", "other"]), rng.random() < 0.7)
                     for _ in range(rng.randrange(6)))
        s = AccountStats(rng.randint(-200, 200), rng.randrange(0, 5000), rng.randrange(0, 999), atts)
        for p in pols:
            check(p, s)


def test_policies_behave_as_documented():
    assert check(fixed(-100, 100), AccountStats(0)) == (-100, 100)
    t = tiers([(0, 10), (100, 50)])
    assert check(t, AccountStats(0, volume=10)) == (-10, 10)
    assert check(t, AccountStats(0, volume=100)) == (-50, 50)
    assert check(turnover(0.5, 20), AccountStats(0, volume=100)) == (-70, 70)
    # an existing balance outside the proposed limits is never excluded
    assert check(fixed(-10, 10), AccountStats(-80)) == (-80, 10)


def test_attestations_are_bounded_and_only_from_trusted_issuers():
    base = fixed(-100, 100)
    pol = attested(base, bonus=20, penalty=40, max_adjust=60)
    good = tuple(Attestation(b"k", "fulfilled") for _ in range(10))
    bad = tuple(Attestation(b"k", "disputed") for _ in range(10))
    untrusted = tuple(Attestation(b"x", "fulfilled", weight_ok=False) for _ in range(10))
    assert check(pol, AccountStats(0, attestations=good)) == (-160, 100)       # capped at +60
    assert check(pol, AccountStats(0, attestations=bad)) == (-40, 100)         # capped at -60
    assert check(pol, AccountStats(0, attestations=untrusted)) == (-100, 100)  # untrusted ignored


def test_clamp_limits_matches_puzzle_rules():
    assert clamp_limits(-999, 999, 0, MAX) == (-MAX, MAX)
    assert clamp_limits(5, -5, 0, MAX) == (0, 0)
