# Chia mutual-credit prototype

A two-member mutual-credit ledger implemented as a custom inner puzzle for the standard Chia singleton v1.1. Each singleton holds one mojo and a signed accounting balance in its curried inner state. Accounting units are not XCH or CATs.

## Run

In a current chia-blockchain source checkout environment (Python version supported by that checkout), ensure the development/test dependencies and `clvm_tools_rs` are installed. From this directory:

```
python test_model.py
python test_sim.py
```

`test_sim.py` compiles the CLSP and uses Chia's lightweight SpendSim with fork activation overrides. It creates two singleton launchers and zero-balance accounts, submits signed bundles, checks the actual child coins, and tries one-sided spends, mismatched amounts, wrong keys, wrong peer state, invalid amounts and limit violations. It uses an anyone-can-spend funding puzzle and deterministic keys strictly for local tests. Do not use these keys or funding puzzle on any public network.

## Protocol

Both accounts commit to an identical, fixed roster/configuration containing the standard singleton module and launcher hashes, both launcher IDs, both BLS keys and individual balance limits. Genesis must be checked by each participant: the intended launcher spends must produce the expected inner puzzle at balance zero. The initial supply is a protocol-level onboarding rule, not enforced by a separate genesis contract in this prototype.

The solution contains `(role amount peer_balance)` where role 0 debits and role 1 credits. Each spend computes its next inner puzzle hash and its expected counterparty's full singleton puzzle hash, using the same configuration and the peer's supplied current balance. Each emits either SEND_MESSAGE (66) or RECEIVE_MESSAGE (67) in puzzle-to-puzzle mode 0x12, committing to the payment direction, launcher IDs and amount. The consensus message matching checks both puzzle hashes; a solution cannot simply nominate an arbitrary counterparty puzzle. Both participants authorize the payment using AGG_SIG_ME, which binds the current coin and network. The singleton top layer wraps the successor inner hash and enforces lineage. There is no external issuance operation or administrator balance adjustment.

The invariant for correctly initialized accounts is A+B=0. A payment of 30 from A to B changes (0,0) to (-30,+30); a reverse payment of 20 changes it to (-10,+10). Both accounts must sign, and a valid spend cannot cross either account's immutable floor or ceiling.

## Validation status

* Executed: five dependency-free Python tests, including 10,000 randomized transfer attempts, signed integer hashing/curry-hash checks, invalid amounts and credit bounds. Python syntax checked.
* NOT executed: CLSP compilation or Chia SpendSim. This environment has no Chia/CLVM dependencies and pip installation failed because network DNS is unavailable. The simulator harness is provided but may need version-specific adjustments. The reference model is not evidence of CLVM or consensus correctness.
* Not audited; do not deploy on mainnet.

## Scope and next step

The roster is intentionally fixed to two accounts: the hardest issue when expanding this is authenticating legitimate peers without allowing a fake singleton initialized with arbitrary credit. Replace the hard-coded roster with a community-controlled membership commitment and authenticated zero-balance onboarding, then add credit-limit governance, multi-account settlement, custom Offer drivers and DataLayer attestations as separate features. Existing Komunitin APIs are not integrated here. Public balances and per-account spend contention are also unresolved. Both sides must sign even incoming payments in this initial protocol; it intentionally does not implement unattended receiving.

References: https://chialisp.com/conditions/ ; https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0025.md ; https://github.com/Chia-Network/chia-blockchain/blob/main/chia/wallet/puzzles/singleton_top_layer_v1_1.py ; https://github.com/Chia-Network/chia-blockchain/blob/main/chia/_tests/util/spend_sim.py
