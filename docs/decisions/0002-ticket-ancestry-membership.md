# ADR 0002: Membership by enrollment-ticket ancestry (no community coin on the payment path)

**Status:** implemented and SpendSim-verified. Supersedes the roster design (tag `v2-roster-baseline`).

> **Partly superseded.** The single admin key described below was replaced by an m-of-n governance singleton (ADR 0003)
> and approvals became content-bound messages (ADR 0008). The ancestry mechanism and the cost findings still apply as written.

## Problem
The v2 community singleton had to be spent in every payment (roster lookup), so the whole
community settled at most one payment per block, and every payment's cost grew with the roster.

## Design
- `ticket.clsp`: a 1-mojo coin with a fixed puzzle `T` (curried with admin key + account code hash).
  Its puzzle hash is the community identity. Spending it needs the admin's AGG_SIG_ME over
  `(id, pk, floor, ceiling, expiry)`, creates the launcher, and asserts (coin announcement) that
  the launcher creates exactly the zero-balance account puzzle.
- `account.clsp`: on every spend, asserts `ID == sha256(sha256(TPARENT, T, 1), LAUNCHER, 1)`.
  A singleton whose launcher was not created by a ticket has no such `TPARENT` (hash preimage), so
  its own spends raise. Counterfeit accounts, and accounts with a non-zero opening balance, cannot move.
- Payments pin the counterparty's full singleton puzzle hash (CHIP-25, mode 0x12), computed from
  the peer's public parameters. A fake peer with other code cannot satisfy the pin; a fake peer
  with genuine code fails its own ancestry check.
- Only the two accounts are spent. Disjoint pairs settle in the same block (tested).

## Revocation and freshness (corrected after adversarial review)
Chia has no read-only state, so an account cannot consult a live revocation list without spending a
shared coin (the bottleneck we removed). Membership is instead an expiring credential:
- each account carries an `EXPIRY` height, enforced with ASSERT_BEFORE_HEIGHT_ABSOLUTE on every payment
  (an expired account can neither pay nor be paid);
- renewal is a spend of the account signed by the admin only (AGG_SIG_ME, bound to that coin).
- **Consequence (tested, X7): the admin can freeze any account immediately** by submitting a renewal
  to a past height, and can re-enable it the same way. The owner cannot self-unfreeze. Balances are never
  altered by this. So revocation is instant and unilateral, not epoch-delayed as first documented;
  the epoch only bounds how long an *un-renewed* member stays active if the admin does nothing.
- Ancestry proofs never go stale; only the expiry does.

## Security assumptions / known gaps
- The admin key is a single point of trust for who may join. Any ticket-holder spend needs its
  signature, but a compromised admin key can mint members. Future: admin as a multisig/singleton.
- The admin can freeze/unfreeze any account instantly (censorship power) but cannot move or change a
  balance. Frozen balances are not forfeited. Making this power accountable (multisig, timelock, appeal)
  is a governance question for Milestone 4.
- Contention remains *per account*: one account can be in one payment per block (tested).
- A payer needs the payee's current public state (pk, limits, expiry, balance) off-chain; wrong state
  fails safely (message mismatch) but discovery/indexing is not built.
- Both parties sign every payment (no unattended receiving), as in v1.
- Cost per spend (extra hashes) is unmeasured. Simulator-only evidence; unaudited.
