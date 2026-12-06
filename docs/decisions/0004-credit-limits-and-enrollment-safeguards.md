# ADR 0004: Governance-approved credit limits and enrollment safeguards

**Status:** mechanism implemented and SpendSim-verified. Policy (who decides limits and on what evidence) is NOT
implemented; that is the rest of Milestone 4. Follows ADR 0003.

> Amended by ADR 0007: MAX_CREDIT is a per-community profile; the Komunitin-compatible profile sets it to 2**63-1 (no effective cap).

## Safeguards bounding a compromised quorum (ADR 0003 open risk)
- `MAX_CREDIT` (immutable, part of the community identity inside `GOV`): the ticket refuses to enroll a member whose
  floor is below `-MAX_CREDIT` or ceiling above `+MAX_CREDIT`, and the account refuses limit changes beyond it.
- `MAX_BATCH` (in the governance config): one governance spend may carry 1..MAX_BATCH approvals.
- Together with the approval spacing `WT`, a quorum can mint at most `MAX_BATCH x MAX_CREDIT` of new credit capacity per
  `WT` blocks, instead of unbounded. Not eliminated: a quorum can still enroll members up to those bounds.
  Choosing production values is an economic decision; the test values (200 / 2 / 2 blocks) are arbitrary.

## Dynamic limits
Account `ROLE 3`: `ARG = (NEW_FLOOR NEW_CEIL)`, authorized by a governance message `("mc/limits/v3" ID NEW_FLOOR NEW_CEIL)`
addressed to the account's current puzzle hash (so it cannot be replayed once the account moves). Rules enforced in the puzzle:
- `NEW_FLOOR <= 0 <= NEW_CEIL`, both within `MAX_CREDIT`;
- `NEW_FLOOR <= BALANCE <= NEW_CEIL`: a limit change can never put a balance out of bounds, so governance cannot confiscate
  or force a default by moving the goalposts. It *can* tighten limits to exactly the balance, which blocks outgoing
  payments; this is equivalent to the freeze power that already exists (ADR 0002/0003).
- Balance and expiry are untouched. Peers see the new limits through the pinned peer state, so no other account changes.

## Not implemented (needs decisions, not code)
- Policy: how a community decides limits (fixed tiers, turnover-based formulas, votes). The mechanism above takes an
  M-of-N approval; an automated policy could be a *governance proposal generator* whose output the quorum signs.
- Participation records as inputs: Milestone 6 (DataLayer). Keep two classes distinct when we get there:
  (1) facts consensus can verify (balances, payment history from spends, signatures), versus
  (2) claims about real-world activity (fulfilment, disputes), which are only attestations by identified parties.
  Credit policy may *weigh* attestations; it must not treat them as proof of work done.
- A member-initiated, lower-risk path (a member voluntarily lowering their own limit) and member-visible notice before a
  limit is lowered.

## Cost lesson
Adding this path grew the compiled account puzzle from ~2,480 to ~2,977 bytes. Chia charges 12,000 per byte of puzzle
reveal, so every PAYMENT now pays ~12M more (108.5M -> 120.6M, +11%) for code that payments never execute. Rare
actions (renew, limits) should move out of the payment reveal, for example a MAST/delegated-puzzle layout where the
account curries only the *hash* of an update puzzle and the solution supplies that puzzle when governance acts. Recommended
before adding any further account features.
