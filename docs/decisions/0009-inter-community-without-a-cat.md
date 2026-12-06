# ADR 0009: Inter-community settlement without issuing a CAT (PROPOSED, not built)

**Status:** proposed. Records the argument so it can be revisited; nothing here is implemented or tested.

## Context
Milestone 5 needs atomic trades between communities that have their own units. The original brief says: do not introduce
CAT issuance merely to represent mutual credit, and do not require participants to acquire economic tokens before participating.
Komunitin's Stellar design uses a shared HOUR asset, trustlines and path payments for this.

## Proposal
- Each community holds one or more **gateway accounts** in the OTHER community. A gateway is an ordinary mutual-credit account.
  Its floor is the exposure the other community is willing to carry; its balance is the running position.
- A cross-community trade is ONE bundle: payer -> gateway (community A), gateway -> payee (community B), with the rate fixed in
  the signed messages. Atomic because both legs are in one spend bundle, exactly like a local payment.
- Multi-hop trades are longer bundles; discovery and routing are off-chain.
- Exposure limits are the gateways' credit limits, adjusted through each community's own governance.
- Standard Chia Offer files can wrap the half-signed legs so that independent parties assemble the bundle; this needs a
  design for aggregating halves across several signers.

## Why not a CAT
- A new token must be acquired before use, which is the barrier mutual credit removes.
- Tokens invite speculation and an issuer; the gateway design needs neither.
- Our accounts are signed balances, not assets; a CAT would add a second, parallel representation to keep consistent.

## When a CAT could be justified (decision criteria)
- To settle NET imbalances between communities in a store of value. That would use an EXISTING asset (XCH or an existing stable
  CAT), not a new issuance, and only for residuals, not day-to-day trades.
- If standard wallet/DEX tooling for Offers is judged essential and only works on CAT/XCH assets. Then evaluate a settlement-only
  wrapper with no issuance to members.

## Open problems
Exchange-rate discovery and updates; who funds and operates gateways; exposure-limit policy; multi-hop failure and cleanup;
attacks between two communities with different governance (not yet tested even for a single hop).
