# Threat model and adversarial review (community protocol)

Evidence level: Chia SpendSim only. Unaudited. Each row below is an executable test in
`tests/consensus/test_community.py` unless marked UNTESTED.

## Who is trusted for what
| Party | Can | Cannot |
|---|---|---|
| Governance quorum (THRESHOLD of n keys, ADR 0003; was a single admin key) | approve enrollments; renew, shorten or freeze any account; rekey after a clawback window | move or alter a balance; debit/credit without the owner's key; replay an approval (messages exist only in the bundle that spends the governance coin) |
| Fewer than THRESHOLD keys | nothing | approve, rekey, or claw back |
| Account owner | pay/receive within own floor/ceiling while unexpired | self-renew; exceed limits; credit themselves without a payer's signature |
| Anyone | create tickets or coins, submit bundles | enroll, forge membership, move another account |

## Attacks and outcomes
| # | Attack | Result |
|---|---|---|
| E1-4 | enroll with no launcher / nonzero opening balance / wrong admin / tampered params | rejected (announcement or signature) |
| E5 | reuse a spent ticket; replay admin signature on another ticket | rejected (DOUBLE_SPEND / BAD_AGGREGATE_SIGNATURE) |
| C1 | counterfeit: genuine code launched without ticket, +100 balance | cannot spend (ancestry preimage unavailable) |
| C2 | counterfeit with borrowed real ticket proof | cannot spend |
| C3 | account with different code as payee | rejected (peer puzzle-hash pin) |
| X1 | genuine code whose inner ID claims a real member's ID but a different launcher | rejected locally (ASSERT_MY_PUZZLEHASH). *Found to be protected only by peers' pins before hardening.* |
| X2 | ancestry proof of wrong length | rejected; length now enforced (boundary-shift hardening) |
| X3 | both sides debit / both credit | rejected (message pairing) |
| X4 | amounts 2^63, 2^64+5, -2^63; non-canonical amount encoding on one side | rejected |
| X6 | replay an accepted bundle | rejected |
| X7 | admin signs a debit; owner unfreezes self | rejected |
| P1-6 | one-sided, mismatched, wrong key, wrong peer state/key, wrong amounts, limits | rejected |
| K1 | two payments touching one account in a block | second rejected (MEMPOOL_CONFLICT): per-account serialization is inherent |
| UNTESTED | second community with different admin interacting with this one (expected to fail by pin, since CONFIG differs) | |
| UNTESTED | reorg behaviour; mempool fee/priority games; admin key rotation (impossible by design) | |

## Findings
1. Admin can revoke instantly (earlier docs said one epoch; corrected in ADR 0002).
2. X1 hardening added: `ASSERT_MY_PUZZLE_HASH` + 32-byte ancestry proof. Cost +5.3M per payment bundle (+5.5%).
3. Economic (not consensus) risk: a member can run to the floor and never renew; the debt remains but is
   unenforceable in the real world. Credit-limit governance and participation records address this.
4. (Resolved in ADR 0003) the single admin key is replaced by an m-of-n governance singleton with timelocks, clawback and rekey. Residual: a colluding quorum can still enroll arbitrary members or freeze accounts.

## Governance attacks (tests G*, X5, X7 in tests/consensus/test_community.py)
| Attack | Result |
|---|---|
| fewer than / more than THRESHOLD signers; signer not in PKS; the same key twice; keys out of order | rejected (runtime error) |
| right signer list, one signature by the wrong key | rejected (BAD_AGGREGATE_SIGNATURE) |
| enrollment / renewal with no governance spend, or with stale governance state | rejected (message not sent or received) |
| approval for ticket A used to enroll via ticket B | rejected |
| second approval before the spacing timelock | held back, lands only after the spacing (created 65, spent 68, WT=2) |
| rekey with duplicate keys / threshold 0 / threshold > n / short key / backdated NOW | rejected |
| second rekey while one is pending; complete before the window | rejected |
| clawback with too few signers | rejected; with THRESHOLD signers it cancels the rekey and completion then fails |
| rekey completes (by anyone); old keyset approves; account given the pre-rekey governance state | old keys dead; stale state rejected; new keyset works |

## Credit limits and enrollment safeguards (tests L1-L4)
| Attack / case | Result |
|---|---|
| payment past a member's floor | rejected; after governance raises the floor the same payment settles (balance -101 vs old floor -100) |
| limits beyond MAX_CREDIT (floor or ceiling); positive floor / negative ceiling | rejected |
| limits that exclude the current balance (either side) | rejected: governance cannot push a balance out of bounds |
| limit change with no governance spend / too few signers / wrong signature | rejected |
| tighten limits to the balance | allowed; payments away from the balance blocked, toward it allowed |
| enroll with floor or ceiling beyond MAX_CREDIT | rejected at the ticket |
| governance spend with more than MAX_BATCH approvals, or none | rejected |
Residual: a colluding quorum can still mint up to MAX_BATCH x MAX_CREDIT per WT blocks.

## Pre-authorized controlled spends (tests M0-M4, ADR 0008)
| Attack | Result |
|---|---|
| delegate or freezer tries to install itself / set the root | rejected (only quorum signers) |
| execute a message that is not in the root; a proof for a different leaf; empty proof; more than MAX_BATCH | rejected |
| replay an executed pre-authorization | rejected (binds the old expiry) |
| delegate changes a slot's floor, ceiling or expiry; uses a short key; someone else signs as delegate | rejected |
| reuse a slot for a second member | rejected (its ticket coin is spent) |
| delegate uses quorum actions (approve, rekey) | rejected |
| non-freezer signs a freeze; stale old expiry | rejected |
| pre-authorized renewal used to undo a freeze | rejected |
| after quorum revocation: slots, freeze, execute | all rejected, immediately |
Not tested: contention starvation of the governance coin; a malicious or mistaken root (the quorum must audit a batch before signing).

## Reorganisation (test_reorg.py)
Simulated with SpendSim's `rewind`, which also clears the mempool. After a rewind past a payment: the indexer reports the original state on the original
coins; the original bundle can be mined again because its inputs are unspent again; and if a conflicting payment is mined in the new history instead, the
original bundle is rejected and the indexer shows only the winning history. Limits: this models one rewind of one block, not competing forks or fee
dynamics. Repeated rewinds hit a reward-coin bookkeeping error inside the simulator, so deeper reorgs were not tested. Applications must treat a payment as
final only after enough confirmations, because balances change when a block is undone.

## Threshold raise (test_governance_raise.py)
Rejected: fewer than THRESHOLD+1 signers, more than THRESHOLD+1, a bad signature among them, and a raise beyond the number of keys. Accepted: THRESHOLD+1
signers raise the threshold immediately and cancel a pending rekey; afterwards the old threshold no longer suffices. It does NOT stop an attacker who already
holds THRESHOLD keys (see ADR 0003).

## Cost (mempool cost units; block max 11,000,000,000)
Chia charges 12,000 per byte of puzzle reveal + solution, so cost is dominated by puzzle *size*, not execution.
| Operation | Cost | Notes |
|---|---|---|
| v1 bilateral payment (2 spends) | ~85-86M | baseline |
| v2 roster payment (3 spends, 3 members) | ~137M | grows with roster |
| payment before governance (2 spends) | ~100.8M |
| payment with governance reference | ~108.5M |
| payment before update-puzzle delegation | ~120.6M |
| **current payment (2 spends)** | **~101.6M** (~108 per block cost budget; ADR 0005) | independent of membership size; ~109 payments fit in a block cost budget |
| enrollment (governance approval + ticket + launcher) | ~99M | one-time; was ~35.6M with a single signature |
| renewal / freeze (governance approval + account) | ~113M | |
| governance rekey start / clawback / complete | ~60M / ~60M / ~55M | rare |
| payment after the governance change | ~108.5M | +7.7% over ~100.8M: the governance reference grew each account's curried config |
| payment after limit-change support | ~120.6M | +11%: account puzzle grew ~500 bytes of code payments never run (ADR 0004) |
CLVM execution alone is ~0.31M per inner puzzle + ~0.05-0.08M singleton wrapper per spend (before the hardening).
Roster design estimate (community spend CLVM measured, account overhead approximated): ~445M/payment at
100 members, ~3.4B at 1,000, ~10B at 3,000 (about the whole block budget).
Size lever for later: the compiled account puzzle is ~2 KB because hash helpers are inlined; a shared
curried library or smaller hashing helper would cut every payment's byte cost.
