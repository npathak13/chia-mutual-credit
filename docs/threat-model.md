# Threat model and adversarial review (community protocol)

Evidence level: Chia SpendSim only. Unaudited. Each row below is an executable test in
`tests/consensus/test_community.py` unless marked UNTESTED.

## Who is trusted for what
| Party | Can | Cannot |
|---|---|---|
| Admin key | decide who enrolls (via signed tickets); renew, shorten or freeze any account instantly | move or alter a balance; debit/credit without the owner's key; reuse a signature on another coin |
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
4. Single admin key is a single point of trust for membership and freezing.

## Cost (mempool cost units; block max 11,000,000,000)
Chia charges 12,000 per byte of puzzle reveal + solution, so cost is dominated by puzzle *size*, not execution.
| Operation | Cost | Notes |
|---|---|---|
| v1 bilateral payment (2 spends) | ~85-86M | baseline |
| v2 roster payment (3 spends, 3 members) | ~137M | grows with roster |
| **current payment (2 spends)** | **~100.8M** | independent of membership size; ~109 payments fit in a block cost budget |
| enrollment (ticket + launcher) | ~35.6M | one-time |
| renewal / freeze | ~49.4M | |
CLVM execution alone is ~0.31M per inner puzzle + ~0.05-0.08M singleton wrapper per spend (before the hardening).
Roster design estimate (community spend CLVM measured, account overhead approximated): ~445M/payment at
100 members, ~3.4B at 1,000, ~10B at 3,000 (about the whole block budget).
Size lever for later: the compiled account puzzle is ~2 KB because hash helpers are inlined; a shared
curried library or smaller hashing helper would cut every payment's byte cost.
