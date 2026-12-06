# ADR 0006: Credit-limit policy is off-chain and pluggable

**Status:** reference policies implemented (`src/mutual_credit/policy.py`, model-tested). Now also driven end to end
through a SpendSim governance spend (`test_batch_policy.py`); the on-chain rules they must satisfy are already consensus-tested (ADR 0004, L1-L4).

Consensus fixes only invariants: `|limit| <= MAX_CREDIT`, `floor <= 0 <= ceiling`, `floor <= balance <= ceiling`, and
the governance quorum must approve. HOW limits are chosen is community policy, so it is a function from history to a
PROPOSAL that the quorum signs; `clamp_limits` makes any proposal satisfy the invariants.

Reference policies (swap freely): `fixed` (CES-style flat limits), `tiers` (more verified volume, larger limit),
`turnover` (limit = base + fraction x volume), `attested` (bounded adjustment from attestations by trusted issuers).

Facts versus claims: balance, volume and age are derivable from chain data. Attestations are signed claims by
identified parties; the policy only weighs those from issuers the operator trusts, bounds the effect (`max_adjust`),
and never treats them as proof that work happened. DataLayer-published attestations (Milestone 6) plug in here.

Also recorded: compiler optimization (`run -O`) yields byte-identical output for all four puzzles, so there is no
free size win there; further savings need structural changes.
