# Komunitin integration analysis (Milestone 7, step 1)

Upstream inspected: https://github.com/community-exchange-network/komunitin at commit `a20bc7d`
(cloned read-only to `~/komunitin-upstream/src`; not vendored here). Files read: `accounting/src/ledger/ledger.ts`
(the interface), `ledger/stellar/account.ts`, `controller/transfer-controller.ts`, `prisma/schema.prisma`,
`test/ledger/stellar.test.ts`. I did NOT read `stellar/currency.ts` (1,545 lines) line by line, so the external-trade
rows below are from the interface docs, not the implementation.

## The good news
- The abstraction exists: `Ledger` / `LedgerCurrency` / `LedgerAccount` in `ledger.ts`; Stellar code is confined to
  `src/ledger/stellar/`. Controllers talk to the interface. A `ChiaLedger implements Ledger` is a plausible drop-in.
- The database already stores economic meaning, not Stellar artifacts: `Account.creditLimit` and a SIGNED `balance`,
  with comments "creditLimit + balance = ledger balance" and "creditLimit + maximumBalance = ledger trustline limit".
  Stellar needs that offset because an asset balance cannot be negative. In our protocol the ledger holds the signed
  balance directly, floor = -creditLimit, ceiling = maximumBalance. The offset layer just disappears.
- Komunitin is CUSTODIAL: the server holds each account's key (`keys().retrieveKey(payer.key)`) and signs the payer
  side; the payee never signs. Our protocol needs both account signatures per payment, but a custodial server can supply
  both, so this is not a blocker for compatibility (it stays a limitation for non-custodial use).
- Transfer states (`new/pending/committed/rejected/failed/deleted`) and payment requests are application-level and
  unaffected; only `committed` -> ledger submission touches the ledger.

## Method-by-method mapping
| Komunitin (`ledger.ts`) | Stellar today | Chia equivalent | Status |
|---|---|---|---|
| `createCurrency` | issuer, credit, admin, external accounts, trustlines | launch governance singleton (m-of-n), derive ticket puzzle hash = community id | designed + tested; offline key ceremony is process, not code |
| `getCurrency(config,data,state)` | build from stored keys | rebuild config from governance id, ticket hash, MAX_CREDIT, UPDATE_HASH | trivial |
| `createAccount({initialCredit,maximumBalance})` | create account, trustline, move credit from credit account | governance-approved ticket enrollment: floor = -initialCredit, ceiling = maximumBalance, balance 0 | tested; see gaps (unbounded max balance) |
| `getAccount/findAccount` | Horizon account lookup | `AccountIndexer` (src/mutual_credit/indexer.py): rebuilds state and history from chain data, every replayed state verified against the child coin's puzzle hash | built and tested (tests/consensus/test_indexer.py) |
| `account.pay` | one signed Stellar payment | two-spend bundle (payer debit + payee credit) with pinned peer state | tested; server signs both sides |
| `balance()` / `maximumBalance()` | trustline math | read from the indexed state | built (via the indexer) |
| `update()` | reload account | re-run the indexer | built (via the indexer) |
| `updateCredit` | move assets to/from the credit account | governance-approved limit change (`set-limits`) | tested; each change needs a quorum approval (see gaps) |
| `updateMaximumBalance` (owner-initiated) | owner changes trustline limit | owner-signed TIGHTENING (OP 4, ADR 0011); raising back up needs governance | partly built; raising own max up to a community bound is not |
| `disable` / `enableAccount` (pool) | remove account from ledger, park balance in a pool | freeze/unfreeze by renewal to a past/future expiry; balance stays on-chain | tested (X7) and a cleaner fit than the pool |
| `delete` | remove account, return balance to credit account | owner-signed close at zero balance, melting the singleton (OP 5, ADR 0011) | built; positive balances are paid out first |
| `getTransfer(hash)` | tx by hash | per-account transfer history (payer, payee, amount, spent coin id, height) | built (history); lookup by bundle hash across accounts not built |
| events `transfer`, `incomingTransfer`, `stateUpdated(cursor)` | Horizon stream + cursor | block-height cursor and watcher over account coins | NOT built |
| `quotePath`, `externalPay`, `getExternalBalances`, `reconcileExternalState`, `updateExternalOffer`, `incomingHourTrade`, external trader/issuer | HOUR asset, trustlines, path payments, offers | Milestone 5 (bilateral credit lines + Offers) | NOT built; the largest block of upstream surface |
| `KeyPair` (Stellar ed25519), `sponsor` | signing, fee/reserve payer | BLS keys; sponsor = source of 1-mojo carrier coins/fees | type swap needed in `ledger.ts` |

## Gaps that need a design decision (not just code)
1. **Admin-signed payments. RESOLVED (ADR 0007):** use pre-signed halves (Offer-style); no admin debit power. Original note: Komunitin lets an admin key pay on behalf of an administered account
   (`submitTransfer(transfer, admin)`). Our accounts deliberately do NOT let governance debit. Options: a curried
   per-account `ADMIN_PK` (server-held, as today), or drop administered payments in the Chia profile.
2. **Operational vs. quorum authority. RESOLVED (ADR 0008):** pre-authorized controlled spends; the server executes, it does not decide. Original note: Credit changes and enrollments are everyday admin actions in Komunitin; ours
   need a governance quorum spend, which the prefarm-style design wants offline. Likely answer: a tiered model, an
   online delegate key with bounded, rate-limited authority (small limit changes, enrollments up to MAX_BATCH) and the
   offline quorum for rekey and large changes. Not designed.
3. **Unbounded maximum balance. RESOLVED (ADR 0007):** the Komunitin profile uses MAX_CREDIT = 2**63-1. Original note: `maximumBalance` is optional (no limit) in Komunitin; ours always has a ceiling
   within MAX_CREDIT. Use a large MAX_CREDIT or add an explicit "unbounded" ceiling.
4. **Amount scale.** Komunitin uses BigInt with 7 decimals. We use integers < 2^63; same scale works, but it must be
   fixed in the adapter and checked against MAX_CREDIT.
5. **Indexer/event source.** Everything read-side (balances, history, hashes, events) needs a chain watcher over
   singleton lineage. This is the largest piece of new engineering for the core (non-external) path.
6. **Concurrency model.** Stellar serializes per-account sequence numbers; ours serializes per account coin per block
   (tested). The adapter must queue or retry payments touching the same account in the same block.
7. **Bridge language.** Komunitin is TypeScript, our tested code is Python/SpendSim. Pragmatic path: a small Python
   service exposing the ledger operations over HTTP plus a thin `ChiaLedger` TypeScript client, so SpendSim-tested code
   is what runs. A pure-TypeScript path would need Chia SDK bindings for Node; I have not verified their maturity.

## Compatibility testing plan
- `test/ledger/stellar.test.ts` is a single "Creates stellar elements" suite, so little upstream ledger-level test
  coverage exists to reuse. The real compatibility suite is `pnpm test-server`, which exercises the HTTP API against a
  ledger. Plan: run it with the ledger swapped for `ChiaLedger` backed by the simulator, treating failures as the gap list.
- Upstream expects Postgres and Stellar quickstart via docker; the Chia profile replaces only the Stellar container.

## Status of the adapter work
Built: the indexer (reads), governance/enrollment/payment/limit/freeze/close/linked-payment operations in SpendSim, the batch tool.
NOT built: the service that exposes these as the `Ledger` operations over HTTP, a TypeScript `ChiaLedger` client, the event feed and
cursor, payment queueing for same-account contention, and running Komunitin's own tests against it. Node, npm and Docker are available
in this environment, so running upstream's suite is feasible once the adapter exists; I have not tried to run it.

## Suggested order
1. Indexer + `ChiaLedger` for the core path (createCurrency, createAccount, pay, balance, updateCredit, disable/enable).
2. Decide gaps 1-3 (admin payments, tiered authority, unbounded ceiling).
3. Run `pnpm test-server` against it; list what fails.
4. Milestone 5 for the external-trade surface.
