# Chia-native mutual credit

Signed mutual-credit balances held in Chia singleton state (Chialisp), intended as a settlement
layer that can replace Komunitin's Stellar accounting backend. One evolving protocol, not
versioned forks. Not audited; do not deploy on mainnet. Passing SpendSim is not production readiness.

## Layout
```
puzzles/include/hashes.clib   shared tree-hash / curry-hash library
puzzles/bilateral/            two-member protocol (regression baseline, git tag v1-baseline)
puzzles/community/            ticket-enrolled members, stateless multilateral payments (ADR 0002)
src/mutual_credit/harness.py  shared SpendSim helpers (compile, fork-activated constants)
tests/model/                  pure-Python reference model + puzzle lint (NOT consensus evidence)
tests/consensus/              Chia SpendSim tests (source of truth), incl. adversarial cases
docs/decisions/               architecture decision records
docs/threat-model.md          trust model, attack results, measured costs
src/mutual_credit/policy.py   reference credit-limit policies (off-chain proposals; ADR 0006)
docs/proof-of-concept-v1.md  what v1 demonstrates; docs/v1-*, v2-* are the original design notes
```

## Setup / run
```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
pytest tests            # or: pytest tests/model ; pytest tests/consensus
```
Tested with Python 3.14, chia-blockchain 2.7.6, clvm_tools_rs 0.4.0.

## Status
- Bilateral: 12 SpendSim checks pass (regression baseline).
- Governance (ADR 0003): m-of-n (3-of-5 in tests) governance singleton replaces the single admin key; approvals
  are messages, with rate-limit timelock, rekey, clawback and permissionless completion (Chia prefarm pattern).
- Recommendation (ADR 0007): run with a credit cap (MAX_CREDIT); the uncapped profile exists only for Komunitin compatibility.
- Pre-authorized controlled spends (ADR 0008): no discretionary online key; the quorum signs a Merkle root of
  approvals, anyone executes them, a delegate only assigns pre-minted slots, a freeze key can only freeze.
- Credit limits (ADR 0004): MAX_CREDIT and per-spend approval caps bound a compromised quorum; governance-approved
  limit changes that can never exclude a member's balance. Limit *policy* is still open.
- Community (stateless, ADR 0002): admin-signed ticket enrollment, multilateral payments that spend
  only the two accounts, concurrent settlement of disjoint pairs in one block, counterfeit-member
  rejection (no ticket ancestry / different code), expiry + admin renewal as bounded-staleness revocation.
  The earlier roster design is tag `v2-roster-baseline`.
- Open: credit governance,
  inter-community settlement, DataLayer, Komunitin adapter.
