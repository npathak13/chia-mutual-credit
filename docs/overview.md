# Mutual credit on Chia: a reference implementation (prototype)

> **Status: research prototype.** Everything here was verified only in Chia's local simulator (SpendSim). It has
> not been audited, has never run on a real network, and is not production software. It is not affiliated with,
> or endorsed by, the Community Exchange System or Komunitin. Please read it critically; section 9 lists what
> we would most like feedback on.

## 1. What this is, in one paragraph
Mutual-credit systems such as CES let members trade without a prior stock of money: when A pays B, A's balance
goes negative and B's goes positive, and the community's balances always sum to zero. Komunitin implements this
today on the Stellar network, where assets cannot be negative, so negative balances are represented indirectly
(see section 4). This project asks a narrower question: **can the mutual-credit rules themselves, signed balances,
credit limits, reciprocal updates, membership, be enforced directly by a blockchain's consensus rules, using
Chia's existing features, without inventing a token?** In the simulator, the answer so far is yes for the core.

**What it is not:** a cryptocurrency, a token or a new coin. No one buys anything to join. There is no scarcity
and no issuance. (Section 8 explains why we do not plan a token for settlement between communities.)

## 2. The core idea
- **An account is a coin that carries state.** Each member's account is a Chia "singleton": a coin that is
  replaced by a successor every time it is spent, so it has a persistent identity. The coin holds one mojo
  (a trillionth of an XCH); that is only a carrier. The economic balance is a signed integer written into the
  account's program (a Chialisp puzzle) and is independent of the coin's value.
- **A payment is two halves that settle together or not at all.** The payer's spend lowers their balance; the
  payee's spend raises theirs by the same amount. Each half contains a message addressed to the other, and the
  network only accepts the bundle if both messages match. Neither half works alone.
- **The rules live in the account's program**, so the network refuses anything that breaks them:
  amounts must be positive and match on both sides; both parties must authorise with their own key;
  the new balance must stay within the member's credit limits; the other side must be a genuine member account
  in the same community; and balances therefore always sum to zero (verified in every test).

## 3. What a CES member would recognise
| In a CES-style community | Here |
|---|---|
| Member account with a credit limit and a maximum balance | An account with a floor (negative limit) and a ceiling, enforced on every payment |
| Joining the community | Enrollment: a zero-balance account created with the administrators' approval; nobody can open one with a starting balance |
| Community administrators | A **governance quorum** of m-of-n keys (we test 3-of-5), modelled on how Chia's own pre-farm is secured, with offline keys, timelocks and a veto window on key changes |
| Suspending a member | A **freeze**: the account cannot pay or be paid; the balance is kept, not confiscated |
| Annual renewal | Accounts carry an expiry height and are renewed by approval; not renewing is how access lapses |
| Changing a credit limit | Approved by governance; the new limits must still contain the member's current balance |
| A request for payment | Pre-signed "halves": the payee signs their half in advance and the payer completes it later |

## 4. Relationship to Komunitin's current design
This comparison is based on reading the upstream repository (commit `a20bc7d`), not on running it.
- Komunitin already keeps a signed `balance` and a separate `creditLimit` in its own database; the
  comments in its schema note that the ledger holds `creditLimit + balance` because a Stellar asset balance cannot
  be negative. On Chia the signed balance is stored directly, so that offset layer is not needed.
- Komunitin's server is custodial: it holds member keys and signs for them. Ours can work the same way (the
  server signs both halves), and the design also allows members to hold their own keys.
- Komunitin lets an administrator key pay on behalf of an account. We chose not to give governance any power to
  debit; pre-signed halves cover the use cases (analysis in `docs/komunitin-integration.md`).
- **What we have not done:** nothing of Komunitin's server runs on this yet. There is no adapter, no indexer, and
  none of its API tests have been run against it. Komunitin also covers inter-community trades, Credit Commons
  integration, top-ups through a payment provider and a production stack; we have only addressed the ledger core.
  Please do not read this as "a replacement"; it is a demonstration of one layer.

## 5. What has been shown (all in the simulator)
Counts: 28 automated tests (ten consensus suites); the main consensus run has about 120 checks, many of them attacks that must fail.
Rejections are reported with the network's own error code, so a pass means it failed for the intended reason.

| Property | Evidence |
|---|---|
| Reciprocal updates, conservation, limits, signatures | one-sided, mismatched, wrong-key, wrong-state and over-limit payments all rejected; sums stay zero |
| Many members without a global bottleneck | two unrelated payments settled in the same block; payments between the same account in one block conflict (inherent) |
| Membership cannot be forged | accounts launched outside the approval path, with borrowed proofs, or running different code, cannot trade |
| No opening balance | enrollments with a non-zero balance are rejected |
| Governance quorum | too few, too many, duplicate, misordered or outsider signers rejected; rekey with a veto window; instant revocation |
| Limited keys | a delegate key can only assign pre-minted enrollment slots; a freeze key can only freeze; neither can create credit |
| Pre-authorised actions | the quorum signs a batch in advance; anyone can execute it with no signature; replays and substitutions rejected |
| Credit limit changes | governance can raise or tighten limits but can never put a balance out of bounds |
| Cost | a payment costs about 101.6M cost units (Chia's block limit is 11B), roughly 108 per block; the bilateral baseline was about 85M |

## 6. Trust model (who can do what)
| Party | Can | Cannot |
|---|---|---|
| Governance quorum (m of n offline keys) | approve enrollments; renew, freeze, unfreeze; change limits; rekey | change or move a balance; debit anyone; act with fewer than m keys |
| Anyone | execute actions the quorum already signed | do anything not in the signed batch |
| Delegate key | assign pre-minted slots to member keys with the quorum's exact terms | change terms; use quorum actions |
| Freeze key | freeze an account | unfreeze; create credit |
| A member | pay and receive within their limits while unexpired | self-renew; exceed limits |
Residual risk: a colluding quorum can still enroll members up to the configured credit cap, or freeze accounts. A cap
(`MAX_CREDIT`) limits the damage and we recommend using one; a no-cap profile exists for compatibility.

## 7. Limitations and things we have not solved
- **Simulator only, unaudited.** A one-block reorganisation is tested; competing forks, fee markets, hostile load and long-running operation are not.
- **Privacy:** an account's balance and keys are visible on the public chain when it is spent. Mutual credit often
  involves sensitive trading information; this design does not hide it.
- **A member needs a one-mojo carrier coin and, on a busy network, a transaction fee,** so some XCH is needed
  somewhere; a custodial server can supply it, but "no token to acquire" means no community token.
- **Per-account throughput:** one account can be in one payment per block.
- **Cost:** a payment costs about 101.6M cost units, a cross-community trade about 300M (two communities) or 478M (three).
- **Exchange rates** in cross-community trades are agreed off-chain; each leg's signer enforces its own amount, but the payer's signature does not bind what
  the payee receives.
- **Governance is real power:** freezing is immediate, and the quorum decides membership; the design bounds and
  makes it visible, not removes it.
- Production timelocks and caps need real values. A departing member with a negative balance is a community policy matter (section 7b).
- **No tooling yet** for generating, reviewing and signing the quorum's batches offline.
- Our readings of Chia's pre-farm design came from its documentation, not its source code.

## 7b. Leaving a community
Komunitin's terms of use already describe leaving: a member can close their account when the balance is zero or positive, and any
positive balance is transferred to an account they choose (checked in the upstream repository at commit `a20bc7d`).
Our design keeps that rule and it is implemented (ADR 0011): a member closes at a zero balance with their own key, which ends the
account's singleton; a positive balance is first paid to another account. A negative balance cannot close. Note that a positive balance is a claim on other members' goods and services, not
money. A member who wants fiat for it can already sell it by paying another member or the community and settling the fiat side
off-chain; offering a built-in cash-out would turn credit into a redeemable asset and shift risk onto whoever buys it, which is a
policy decision for each community rather than something this software should assume. Members never hold the inter-community voucher
described in section 8; only communities do.

## 8. Settlement between communities (gateway version built; token version not)
A gateway-account prototype is implemented and tested (`docs/decisions/0010-gateway-inter-community-settlement.md`): one atomic
bundle moves value between two communities with different units, at about 3x the cost of a local payment. The rest of this section
describes the token question that remains open.
The mechanism uses what already exists: each community has gateway accounts, and a trade across
communities is one atomic bundle (payer to gateway in A, gateway in B to payee), with exchange rates and
exposure limits set between the communities. **We do not plan to issue a token (a Chia CAT) for this**, because
it would reintroduce the thing the project exists to avoid: something members must acquire first. The one case
where a CAT might earn its place is settling net imbalances between communities in a pre-existing asset, which would
use an existing token, not a new one. See `docs/decisions/0009-inter-community-without-a-cat.md`.

## 8b. Economic records and DataLayer (built and tested)
Agreements, fulfilment attestations and disputes are records that carry their parties' own signatures, so a store's writer cannot forge them
(ADR 0012). They are published in a real Chia DataLayer store: the Merkle root is anchored on chain, anyone can check a record's inclusion proof
against that root and then check the parties' signatures, and the verified records feed the credit-limit policy. Tested in the simulator using
Chia's own DataLayer puzzles and data store; the DataLayer service, subscriptions and mirrors (which need a running node) are not exercised.

## 9. What we would like to hear from the community
1. Does the **administrator model** (quorum, pre-authorised batches, a freeze key, no power to debit) match how
   communities actually operate? What routine actions are we missing?
2. **Credit-limit policy:** which rules do communities use (flat, tiered, turnover-based)? We ship reference
   options but have no evidence for which fit.
3. Is **public balance visibility** acceptable, and for which communities?
4. How should **unattended receiving** work for non-custodial members?
5. What do **inter-community trades** need to look like in practice (rates, limits, who runs gateways)?
6. Anything in the semantics above that **differs from how CES actually works**.

## 10. Reproducing the results
```
git clone <this repository> && cd chia-mutual-credit
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
python -m pytest tests -q                                           # 28 tests
python tests/consensus/test_community.py | grep -E '^PASS|rejected'   # the full run
python tests/consensus/test_community.py --uncapped | grep -E '^PASS' # no-cap profile
```
Tested with Python 3.14, chia-blockchain 2.7.6, clvm_tools_rs 0.4.0.

## 10b. Tests by area
`test_community.py` (core protocol, governance, pre-authorised spends, limits), `test_intercommunity.py` (gateway trades),
`test_owner_actions.py` (tighten, close), `test_batch_policy.py` (policy to batch to chain), `test_indexer.py` (state from chain),
`test_datalayer.py` (records in a real DataLayer store), `test_multihop.py` (three communities, hostile community), `test_governance_raise.py`
(threshold raise), `test_reorg.py` (undoing blocks), `test_bilateral.py` (the original baseline), plus model tests for the policies, records and the compiler-trap lint.

## 11. Where to read more
- `docs/decisions/` ADRs 0001 to 0012: each design decision, with its alternatives and open risks.
- `docs/threat-model.md`: every attack tried, its result, and measured costs.
- `docs/komunitin-integration.md`: mapping of Komunitin's ledger interface to this design, and the gap list.
- `docs/research/tiered-authority-options.md`: what exists on Chia for delegated authority.
- `docs/proof-of-concept-v1.md`: the original two-member proof of concept (git tag `v1-baseline`).

## Glossary (Chia terms)
**Singleton**: a coin that is always replaced by exactly one successor, so it has a lasting identity.
**Puzzle / Chialisp**: the small program that decides how a coin may be spent.
**Spend bundle**: a set of spends the network accepts all together or not at all.
**Mojo**: the smallest unit of XCH (10^-12). **CAT**: Chia's standard token format.
**Offer**: a half-signed bundle that another party can complete. **SpendSim**: Chia's local test simulator.
**Cost units**: Chia's measure of block capacity; roughly 12,000 per byte of puzzle plus signature and execution costs.
