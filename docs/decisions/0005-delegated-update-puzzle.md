# ADR 0005: Rare account actions live in a hash-pinned update puzzle

**Status:** implemented and SpendSim-verified.

Chia charges 12,000 per byte of puzzle reveal, so any code in an account puzzle taxes every payment. Renewal and
limit-change code (ADR 0003/0004) had pushed payments to ~120.6M.

Change: `account.clsp` keeps only the payment path plus a delegator. `updates.clsp` (renew, limits) is not in the
account; the account curries only its tree hash (`UPDATE_HASH`, inside CONFIG and the ticket, so part of the community
identity). On a governance-approved update the solution supplies the program; the account checks `th(program) ==
UPDATE_HASH` and runs it with the account's OWN state, so it cannot misstate balance, limits or identity.

| | account bytes | payment cost | renewal cost |
|---|---|---|---|
| before (code inline) | 2,977 | ~120.6M | ~120.1M |
| after (delegated) | 2,152 | ~101.6M (-16%) | ~138.4M (rare path pays) |

Tests U1/U2: a substituted update program (balance-forgery attempt), an unknown op, and an op that does not match the
governance approval are all rejected. Not yet tried: compiler optimization (`run -O`), which may shrink every puzzle further.
Cost for reference: v1 bilateral ~85M.
