# ADR 0009: Inter-community settlement: gateway accounts, and a voucher CAT held only by communities (PROPOSED, not built)

**Status:** proposed. The gateway-only baseline is now implemented (ADR 0010); the voucher CAT is not. Records the argument so it can be revisited; nothing here is implemented or tested.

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

## Revision after discussion: a narrowed role for a CAT
The case against a CAT was too broad. The strongest argument FOR one is that Chia already has exchange infrastructure
(Offers, order books, price discovery) that only handles XCH and CATs. If inter-community units are CATs, communities get
rate discovery and matching without us building discovery and routing.
Revised position: no CAT at the MEMBER level (members never hold, acquire or see one), but a candidate **inter-community voucher CAT**
held only by gateways:
- A community's voucher is minted only against that community's own treasury account: the TAIL requires a CHIP-25 message from a
  treasury-account spend of the same amount in the same bundle. Supply is therefore backed 1:1 by treasury credit and capped by the
  treasury's exposure limit.
- Vouchers are positive claims, so the unsigned-amount problem does not arise: the negative side lives in a separate mutual-credit account.
  (Why a CAT cannot represent MEMBER balances: CAT amounts are unsigned, so mutual credit would need pre-issued credit tokens and an
  offset, which is the Stellar design this project avoids.)
- Redemption burns the voucher and credits a member account in one atomic bundle.
- Gateways trade vouchers using standard Offers; rates are set by the market rather than by us.
Costs to weigh: a second representation of value to keep consistent, an issuer-risk story for holders, and a TAIL we must get right.
Plan: build the gateway-only version first as the baseline, then the voucher CAT, and compare on the same test scenarios.
