# Chia-native mutual credit (research prototype)

Signed mutual-credit balances held in Chia singleton state (Chialisp), explored as a settlement layer for
mutual-credit communities such as those on CES/Komunitin. No token is issued.

**Start here: [docs/overview.md](docs/overview.md)**, a plain-language explanation of what has and has not been shown.
Prototype, simulator-only, unaudited; not affiliated with CES or Komunitin.

## Layout
```
puzzles/include/        shared Chialisp helpers (tree hashes, account hashing)
puzzles/bilateral/      two-member protocol: the original regression baseline (git tag v1-baseline)
puzzles/community/      account, enrollment ticket, governance singleton, delegated update puzzle
src/mutual_credit/      SpendSim harness; reference credit-limit policies (policy.py)
tests/model/            pure-Python checks, puzzle lint, policy tests (not consensus evidence)
tests/consensus/        Chia SpendSim tests, including the adversarial suite (source of truth)
docs/                   overview, ADRs (decisions/), threat model, Komunitin analysis, research notes
```

## Run
```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
python -m pytest tests -q
python tests/consensus/test_community.py | grep -E '^PASS|rejected'
```
Python 3.14, chia-blockchain 2.7.6, clvm_tools_rs 0.4.0. Test keys and funding are for the simulator only.

## Status
Done in the simulator: bilateral baseline, multilateral payments, forgery-resistant membership, m-of-n governance,
pre-authorized controlled spends, credit-limit changes, pre-signed payment halves, cost measurement.
Open: inter-community settlement, DataLayer records, Komunitin adapter, audit. Details and limits: docs/overview.md.
No license has been chosen yet.
