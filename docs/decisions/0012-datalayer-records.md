# ADR 0012: Economic records as self-authenticating data, published in DataLayer-style stores

**Status:** implemented and verified in two layers.
1. Record format, signature verification and the link into limit policy: `src/mutual_credit/records.py`, `tests/model/test_records.py`.
2. A REAL DataLayer store, run in SpendSim: `src/mutual_credit/datalayer.py`, `tests/consensus/test_datalayer.py`. It uses Chia's own
   DataLayer store singleton (`chia.wallet.db_wallet.db_wallet_puzzles`: a singleton whose inner layer holds the Merkle root, updated with a
   `-24` metadata condition) for the on-chain half, and Chia's own `DataStore` (`chia.data_layer`) for the off-chain Merkle tree and proofs of inclusion.
   Verified: the on-chain root equals the DataStore root; an inclusion proof checks against the ON-CHAIN root; an edited record does not match the committed
   leaf and also fails its signatures; only the owner's key can publish a root; the root history is read back from chain data alone with every step verified;
   a proof from an old root is visibly stale; verified records feed the credit-limit policy. Cost: about 11M to launch a store, 36M per root update.
   Not covered: the DataLayer SERVICE and RPC, subscriptions, mirrors and file servers, which need a running node and wallet, and who may write beyond a
   single owner key (no writer or delegate roles were found in the documentation read). The earlier statement that DataLayer cannot be run here was
   too broad: the on-chain puzzles and the off-chain store are importable and were used directly.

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
- Running the DataLayer service itself (RPC, subscriptions, mirrors, file servers) against a node. The in-memory `RecordStore` in records.py is a stand-in used by
  unit tests; `datalayer.py` is the real path.
- Independent registries: nothing yet defines how communities list or trust each other's stores (CADT's governance-store idea is the likely model).
- Linking records to payments (an agreement settled by payment X) is by convention only; consensus does not check it.
- Privacy: committed data is publicly visible; records here contain no personal data by design, but terms free text could.
- Revocation/corrections: a correction is a new record; there is no retraction mechanism beyond that.
- A record's signer must be an enrolled member key, which requires reading enrolled accounts from the chain (the indexer, Milestone 7).
