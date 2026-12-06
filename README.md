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
Also done: gateway-based inter-community trades (including a two-hop trade across three communities), a real DataLayer store in the simulator,
immediate governance threshold raise, a reorg test, owner-signed tighten/close, batch tooling, self-authenticating records, a chain indexer.
Open: the optional voucher CAT, the DataLayer service/RPC/mirrors (needs a node), audit. Komunitin integration is analysed (docs/komunitin-integration.md) but deliberately not built. Details and limits: docs/overview.md.

## License
GNU Affero General Public License v3.0 only (`AGPL-3.0-only`), the same license Komunitin uses. See `LICENSE`.
This project depends on, but does not include, Chia's Apache-2.0 libraries (`chia-blockchain`, `clvm`, `clvm_tools_rs`),
which are compatible with AGPL-3.0 use.
