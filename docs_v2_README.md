# Mutual credit v2 — multilateral community prototype

Run in the existing v1 virtual environment:

```sh
python test_model.py
python test_sim.py
```

For a fresh environment install `chia-blockchain` in a virtualenv. Uses the same SDK APIs as v1. Python syntax and reference-model tests were checked; CLVM compilation and SpendSim have not been executed in the authoring environment (Chia dependencies absent).

## Design

The community is a standard one-mojo singleton, initialized with an empty roster. Each member is a separate one-mojo singleton with a signed economic balance, owner key and immutable bounds. The shared configuration commits to the community launcher ID, both compiled module hashes, singleton constants and administrator public key. A client must trust/verify the community genesis (empty roster and correct configuration) before accepting its records.

Enrollment spends the community singleton and the new standard launcher in one bundle. The administrator signs the member ID, key and bounds. The community derives the launcher ID from the funding coin ID and verifies the standard launcher's coin announcement for the precise zero-balance account puzzle and amount. The launcher solution uses empty metadata. This prevents registering a nonzero opening balance or an arbitrary puzzle. Enrollment is append-only; there is no removal or limit change yet.

Payments spend the community singleton plus two distinct registered accounts. The community checks the roster, derives the authentic account puzzle hashes at their supplied balances, and emits two matching CHIP-25 messages (mode 18 / 0x12). Each account requires the community singleton puzzle hash derived from its supplied roster, signs the message with AGG_SIG_ME, checks its own bounds and recreates its successor. Amount and role are bound into each message. No admin signature is needed on payments. The community recreates itself with unchanged roster. Both participant signatures are required, just as in v1.

Example: Bob pays Alice 30; Alice pays Charlie 20. Balances (Alice, Bob, Charlie) become (10, -30, 20), with Bob's coin untouched by the second trade. The harness checks this, then attempts invalid transfers and enrollment, and reaches a valid ceiling boundary.

## Tradeoffs / scope

- Community singleton is consumed on every trade: a serialization bottleneck, chosen for a simple authenticated roster and proof of concept. A future design could use authenticated membership proofs against a commitment without a global spend per payment, with careful freshness/revocation semantics.
- Roster is a linear list, committed to state; costs grow with membership. No Merkle proof optimization.
- No offers driver, DataLayer, cross-community payments, indexer or Komunitin adapter yet.
- No production key management, fees, privacy, concurrency/reorg handling, or security audit. Test funding uses anyone-can-spend coins and deterministic keys, simulator only.
- Reference model tests validate arithmetic, not consensus; the SpendSim harness must pass before treating the puzzle as validated.
