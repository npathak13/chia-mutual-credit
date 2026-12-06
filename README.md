# Chia-native mutual credit

Signed mutual-credit balances held in Chia singleton state (Chialisp), intended as a settlement
layer that can replace Komunitin's Stellar accounting backend. One evolving protocol, not
versioned forks. Not audited; do not deploy on mainnet. Passing SpendSim is not production readiness.

## Layout
```
puzzles/include/hashes.clib   shared tree-hash / curry-hash library
puzzles/bilateral/            two-member protocol (regression baseline, git tag v1-baseline)
puzzles/community/            community singleton + dynamic membership + multilateral payments
src/mutual_credit/harness.py  shared SpendSim helpers (compile, fork-activated constants)
tests/model/                  pure-Python reference model + puzzle lint (NOT consensus evidence)
tests/consensus/              Chia SpendSim tests (source of truth), incl. adversarial cases
docs/decisions/               architecture decision records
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
- Community: enrollment + multilateral payments pass, incl. Bob->Alice then Alice->Charlie
  without Bob's coin spending, and adversarial cases (see ADR 0001 for the earlier failure).
- Open: concurrent settlement (community singleton serializes all payments), credit governance,
  inter-community settlement, DataLayer, Komunitin adapter.
