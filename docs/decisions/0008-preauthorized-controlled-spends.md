# ADR 0008: Pre-authorized controlled spends instead of a discretionary online delegate

**Status:** implemented and SpendSim-verified (tests M0-M4). Resolves the "tiered authority" gap (ADR 0007, docs/komunitin-integration.md gap 2).
Prompted by the observation that signing authority and execution authority need not be the same thing (prefarm precedent).

## Decision
No online key decides anything. The offline quorum authorizes narrow, fully-specified operations in advance; online
infrastructure only EXECUTES them. Three models were compared (bounded delegation, clawback-style veto, pre-authorized
spends); the third was chosen because it removes the need to constrain a discretionary key at all
(docs/research/tiered-authority-options.md).

| Authority | Held by | Can do | Cannot do |
|---|---|---|---|
| Quorum (m-of-n, offline) | key holders | approve arbitrary messages, rekey, sign the root/delegate/freezer in ONE message (`set-auth`), unfreeze | |
| Execution of pre-authorized approvals | ANYONE | submit a Merkle inclusion proof; governance emits that exact approval. No signature | anything not in the signed root |
| Delegate key | server | assign pre-minted enrollment slots to member keys (`slots`) | change a slot's floor/ceiling/expiry; use any quorum action; mint beyond the slots in the root |
| Freeze key | server/monitor | shorten an account's expiry to 1 (`freeze`) | unfreeze; create credit; change anything else |

- Mechanism (borrows the shape of `secure_the_bag`: a commitment to a tree, anyone unrolls, no signature, destinations fixed by the root):
  governance state = `(PENDING ROOT DELEGATE FREEZER)`. Leaves are single-use approval messages (renewals, limit changes) or slot
  descriptions. Our leaves emit CHIP-25 messages, not coins, so the SDK's driver is not reused; only the pattern is.
- Approvals are mode-16 messages whose content binds the target's ID AND current state (old expiry; old and new limits; ticket-derived ID).
  This replaced receiver-puzzle-hash pinning, which cannot be pre-authorized because an account's puzzle hash changes with every payment.
  Side effects, all intended: each approval is single-use, a pre-authorized renewal cannot undo a later freeze (it binds the pre-freeze expiry),
  and a replayed leaf is dead.
- Enrollment supply is the cumulative cap the earlier rate-based bound could not give: only slots present in the signed root can be filled.
- Revocation (`set-auth` with empty values) has no spacing requirement, so the quorum can kill the delegate, freezer and root at once even
  while the delegate is spamming spends.

## Costs (mempool units)
set-auth ~87M; one quorum-approved renewal ~173M; two pre-authorized renewals in one bundle ~260M (~130M each, governance reveal amortized);
slot enrollment ~133M; freeze ~172M; payments unchanged at ~101.6M. The governance puzzle grew to ~5 KB (rare path only).

## Limits and open risks
- Pre-authorization needs foresight: unplanned limit changes and one-off approvals still need a quorum signature. Freeze is the deliberate exception.
- Governance is one coin: executions serialize and cap at MAX_BATCH per spend. A compromised delegate/freezer can spend the governance coin to
  starve others for a block; the quorum can still revoke immediately, but under heavy contention that is a race. Not tested.
- A compromised freezer can freeze members (availability harm, no credit creation); the quorum unfreezes.
- Leaf reuse is prevented by content binding, not by consuming the leaf; if a quorum later re-approves a state equal to a used OLD value, the old leaf revives.
- New: `set-auth` is signed over (root, delegate, freezer) but the root's CONTENT is only reviewable off-chain; the quorum must verify the batch before signing.
- Batch tooling now exists (`src/mutual_credit/batch.py`, tested end to end in `tests/consensus/test_batch_policy.py`): build the tree, serialise to a
  human-readable JSON file that re-derives its root, and audit every item against chain state before the quorum signs (stale old values, limits
  that exclude a balance or exceed the cap, unknown accounts all flagged). Not built: the offline signing workflow itself (carrying an unsigned
  bundle to air-gapped signers) and publication of batches.
