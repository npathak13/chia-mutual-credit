# ADR 0007: Pre-signed halves (Offer-style) replace admin-signed payments; credit cap is a profile

**Status:** implemented and SpendSim-verified (tests O1-O3 and the uncapped run). Resolves Komunitin gaps 1 and 3 (docs/komunitin-integration.md).

## Administered payments are not needed
Komunitin lets an admin pay on behalf of an account. We keep governance unable to debit anyone. The same
use cases work with half-signed bundles, the Chia Offer pattern: a payment is already two independently signed halves
(payer debit, payee credit) tied together by CHIP-25 messages. Either party can sign their half ahead of time and
the counterparty completes the bundle later.
- O1: the payee signs the credit half, three blocks pass, the payer completes it. This is Komunitin's payment-request flow.
- O2: a half is bound to the signer's CURRENT coin (AGG_SIG_ME) and the pinned peer state; once either account moves, the
  half is dead. There is no stale-offer replay, and "cancel" is simply spending the account.
- O3: a half cannot be completed with a different amount or a different payer.
- Limits to know: a half stays valid until a coin moves (it has no expiry of its own), and these are our bundles, not the
  standard XCH/CAT Offer file format; wrapping them in that format (and aggregating halves across several parties) is Milestone 5.

## The credit cap is now a profile
`MAX_CREDIT` stays an immutable community parameter, but "no cap" is `MAX_CREDIT = 2**63-1` (the int64 ceiling), which is what
the Komunitin profile should use, as an unlimited `maximumBalance` requires. Verified: limits of +/-(2^63-1) are accepted and
payments up to 2^62 settle.
**Trade-off, stated plainly:** the cap was the bound on what a compromised governance quorum can mint (ADR 0004). With no cap,
that bound reduces to MAX_BATCH per approval window and the quorum's own honesty. The strict profile (small cap) remains the
recommended reference for anyone who wants the stronger guarantee; the capped test run still exercises it.

## Recommendation: use a cap
Reference default = capped. The cap is the only ON-CHAIN bound on what a compromised governance quorum can mint, so
"uncapped" is an explicit opt-in for Komunitin's optional `maximumBalance`, not the default.
Sizing: `MAX_CREDIT` is part of the community identity (ticket and every account's CONFIG), so it cannot be raised later
without migrating to a new community. Choose it with real headroom (roughly 10-100x the largest limit expected to be
granted) so it is a guardrail, not a daily constraint. The per-member limits that policy sets (ADR 0006) live far below it.

## Tiered authority: SUPERSEDED by ADR 0008 (pre-authorized controlled spends)
(Original note:)
An online delegate with bounded, rate-limited authority plus the offline quorum for rekeys and large changes is the intended
direction. The open problem: governance approvals are opaque (target, message) pairs, so bounds on "how large a change"
cannot be enforced without typed approvals. That needs a design pass before code.
