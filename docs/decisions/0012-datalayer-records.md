# ADR 0012: Economic records as self-authenticating data, published in DataLayer-style stores

**Status:** record format, verification, Merkle commitment and the link into limit policy are implemented and unit-tested
(`src/mutual_credit/records.py`, `tests/model/test_records.py`). **Actual DataLayer is NOT integrated or run**: it is a service that
needs a full node and wallet, and the research found no way to simulate it here.

## What the CADT / DataLayer research established
(from Chia's DataLayer RPC/CLI docs and the CADT v2 guide; read through summarising fetches, so verify before relying on details)
- A store is a singleton on chain whose state commits to a Merkle root of key/value pairs; the data itself lives off chain in files served
  by the publisher and mirrors. Third parties verify a key/value against the on-chain root with `get_proof` / `verify_proof`; proofs are
  over CLVM hashes of keys and values.
- Subscriptions and on-chain mirrors let independent parties replicate a store. Roots are kept in history.
- CADT patterns worth reusing: one store per concern (an organisation is four stores: org, registry, data-model version, file store) plus a
  pointer store; stage locally then commit to chain; `<table>|<id>` keys with JSON values; a governance-body store listing registries and
  pick-lists, which other nodes subscribe to.
- What CADT does NOT solve: write authority is simply store ownership (API keys are access control on the API only); validity is schema and
  pick-list checks, so trust sits with the governance-body owner; no dispute or versioning model beyond "write a new root"; removing a registry
  deletes its data locally; availability depends on whoever serves the files.
- Not found in the pages read: DataLayer writer/delegate roles. Whether DataLayer runs on Chia's simulator is unverified.

## Design
Authenticity must not depend on whoever writes the store. Each record names its parties by public key and carries THEIR BLS signatures:
| Kind | Signed by | Meaning |
|---|---|---|
| offering | provider | an offer of a service |
| agreement | provider AND requester | both committed to the terms |
| fulfilment | the agreement's requester | the party who received the work says it was delivered |
| dispute | either party to the agreement | a claim that the agreement was not honoured |
| participation | the member | a self-statement (weak evidence) |
A store gives ordering, availability and a root. A forged or edited record fails its signatures; a record signed by a key that is not an enrolled
member is flagged; fulfilments and disputes must reference an agreement in the store and be signed by the right party.
`attestations_for` converts VERIFIED records about a member into the policy's `Attestation`s: only the COUNTERPARTY of an agreement can vouch for
or dispute the other side, self-statements are ignored, and issuers outside the operator's trusted set carry no weight (ADR 0006).
Consensus facts (balances, payments) and attestations stay separate: records never create or move credit, and a valid signature proves only that
the named key said it, not that work happened.

## Gaps
- Integration with real DataLayer: store creation and ownership, mapping our Merkle proofs to DataLayer's (ours has the same shape, not the same hashing),
  publishing, subscription and mirrors. Needs a running node; best done as an adapter after the format is agreed with the community.
- Independent registries: nothing yet defines how communities list or trust each other's stores (CADT's governance-store idea is the likely model).
- Linking records to payments (an agreement settled by payment X) is by convention only; consensus does not check it.
- Privacy: committed data is publicly visible; records here contain no personal data by design, but terms free text could.
- Revocation/corrections: a correction is a new record; there is no retraction mechanism beyond that.
- A record's signer must be an enrolled member key, which requires reading enrolled accounts from the chain (the indexer, Milestone 7).
