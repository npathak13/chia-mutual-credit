[Back to the README](../README.md)

# How it works

Terms: a *keeper* is one of the signers of the community. A *unit* is one step of balance. *Cost* is the Chia measure of block space (see [Costs](tests-and-costs.md#costs)).

## Accounts and payments

Each member account is a Chia *singleton*. A singleton is a coin that a new coin always replaces, so it keeps one identity. The coin holds one mojo (a trillionth of an XCH). This is only a carrier. The balance is a signed integer in the program of the account (a Chialisp puzzle). The balance does not depend on the value of the coin.

A payment is two spends in one bundle. The payer spends the debit half. The payee spends the credit half. Each half sends a Chia coin message ([CHIP-25](https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0025.md)) to the other half. The message names the payer, the payee and the amount. The network accepts the bundle only if both messages match. Neither half works alone.

Each half checks these rules:

1. The amount is more than zero and less than 2^63.
2. The owner of the account signed the payment.
3. The new balance stays between the floor and the ceiling of the account.
4. The other half belongs to a real account of the same community. The account computes the expected puzzle hash of the other half from the state that the caller gives. A fake or changed account gives a different hash, and the messages do not match.
5. The account has not expired.
6. The account is the genuine singleton for its own ID (see Membership).

Each payment moves equal amounts in opposite directions. So the sum of all balances in a community stays zero. Every test checks this. Two payments between different accounts can settle in the same block. One account can be in one payment per block.

## Membership

The community has an enrollment *ticket*. A ticket is a one-mojo coin with a fixed program. Only a spend of a ticket can create an account. The spend needs the approval of the governance (see below). It also forces the new account to start with a balance of zero.

The ID of an account comes from the ticket by a chain of hashes. The program of the account checks this chain in every spend. A fake account has no ticket, so it cannot give the input of the chain. Its own spends fail. The account also checks that its ID matches the real singleton that holds it. This stops a fake account from claiming the ID of a real member.

An account has an expiry height. Every payment asserts that the account has not expired. Renewal moves the expiry. Not renewing ends the membership. The keepers can also set the expiry to a past height. This pauses the account at once. The balance stays.

The first design kept a list of all members in one community coin. Every payment had to spend that coin, so the whole community could do one payment per block. The cost also grew with the list. At about 3000 members, one payment would use nearly a whole block. The ticket design replaced it. Its payment cost does not depend on the number of members. The old design is in the git tag `v2-roster-baseline`.

## Governance

The governance is a singleton that holds a list of keys and a threshold. The tests use three of five. A set number of keys must sign every action. A key cannot count twice. The design follows the way Chia protects its own pre-farm (see [Sources](sources.md)).

| Action | Who | Rule |
|---|---|---|
| approve | the quorum | signs messages that accounts and tickets accept; one spend can carry a limited number of messages; a minimum time between spends |
| rekey | the quorum | starts a change of keys and threshold; a window of blocks follows in which the quorum can cancel; then anyone can complete it |
| clawback | the quorum | cancels a rekey in the window |
| raise | the quorum plus one | one more key than the threshold raises the threshold by one at once; this also cancels a rekey |
| set-auth | the quorum | sets a Merkle root of pre-approved actions, a delegate key and a freeze key; this has no minimum time, so the quorum can revoke at once |

An approval is a message. It names the exact target account and its state, for example the old expiry. So a message works once. A replay fails, because the state changed. A foreign community cannot approve actions for this community. Accounts accept only messages from the governance of their own community.

## Pre-approved actions

The quorum does not need to be online for routine work. It signs one message, the Merkle root of a batch of actions. The batch holds renewals and limit changes. It can also hold *slots* for new members. Then:

- **Anyone** can run a pre-approved action. They show a proof that the action is in the batch. They need no signature.
- **The delegate key** can only give a slot to a member key. The slot fixes the terms. The delegate cannot change them. The delegate cannot do anything else.
- **The freeze key** can only pause an account. It cannot restore it. The quorum or a pre-approved renewal restores it.

A compromised delegate or freeze key can do little harm. The quorum can revoke both keys at once with one signed message. A pre-approved renewal contains the old expiry. So it cannot undo a later pause.

The batch tool (`src/mutual_credit/batch.py`) builds a batch and writes it as a text file. It builds the same root from the file. It also checks each action against the chain before the quorum signs. It finds old values that no longer match, limits that exclude a balance, limits above the cap, and unknown accounts.

## Credit limits

A community can set a *cap* on every limit. The cap is part of the identity of the community, so it cannot change. I recommend a cap. It is the only rule on the chain that limits how much credit a group of dishonest keepers can create. Choose a cap that is 10 to 100 times the largest limit you expect. A community can also choose no cap (set it to 2^63-1). The tests run both ways.

Rules for limits:

- The keepers can raise or lower limits. The new limits must contain zero and the current balance. So the keepers cannot push a balance out of its range.
- A member can make their own limits smaller with their own key. Only the keepers can make them larger.
- One governance spend can carry only a few approvals. With the minimum time between spends, this limits how much credit the keepers can create in a period.

*Policies* choose limits. A policy is an off-chain function that turns the history of an account into a proposal (`src/mutual_credit/policy.py`). There are four examples: the same limits for all, tiers by volume of trade, a limit that grows with volume, and an adjustment from trusted confirmations. A proposal goes through the batch tool. The chain enforces the rules above, whatever a policy returns.

## Trade between communities

Each community has gateway accounts in the other community. A gateway is an ordinary account. Its floor is the risk that the community accepts. A purchase has one payment in each community. The payer pays the gateway in the first community. The gateway in the second community pays the payee. The amounts can differ, so the rate can differ.

The two payments must be atomic. Each payment is already atomic alone. A Chia condition, `ASSERT_CONCURRENT_SPEND`, ties them. A spend with this condition fails unless another named coin is spent in the same block. The owner signs the link, so nobody can remove it. The links make a cycle. All spends succeed, or none does.

A trade across three communities is six spends in one cycle. It works the same way.

The tests show that these cases fail:

- a missing leg
- a link to the wrong coin
- a removed link
- a direct payment between members of different communities
- a payment past the risk limit of a gateway
- a hostile community that tries to renew, change or enrol accounts of another community

Not solved: the exchange rate is agreed off-chain. Each leg enforces its own amount, but the payer's signature does not bind what the payee receives. The software does not find routes.

## Records and DataLayer

People can publish records: offerings, agreements, confirmations and complaints. Each record names its parties by public key. Each party signs. An agreement needs both signatures. A confirmation needs the signature of the party that received the work. A complaint needs the signature of one party to the agreement. A fake or changed record fails its signatures, even if someone else committed it to a store.

A real Chia DataLayer store publishes the records (`src/mutual_credit/datalayer.py`). The store is a singleton. It holds the Merkle root of the records. The tests use the DataLayer puzzles and the DataLayer data store of Chia. A third party can check that a record is in the store. They read the root from the chain, and they check a proof of inclusion against it. Then they check the signatures. They can also read the full history of roots from the chain. Only the owner key can publish a new root. An old proof does not match a new root.

The community can use verified records when it sets limits. Only the other party of an agreement can confirm or dispute it. A self-statement does not count. Confirmations from untrusted issuers have no weight. The effect is limited. A signature shows that a key said something. It does not show that the work was good.

Not covered: the DataLayer service, the RPC, mirrors and file servers. They need a running node.

## Leaving and reading the chain

A member can close their account at a zero balance. The singleton ends. The closed ID cannot be used again. A member with a positive balance first pays it to another account. A member with a negative balance cannot close. The software cannot make anyone repay. The community decides what to do.

The indexer (`src/mutual_credit/indexer.py`) reads the state and the history of an account from chain data only. The first terms come from the enrollment ticket spend. The indexer applies each later spend. After each step it checks that the result matches the actual next coin. A mistake stops the indexer. It also refuses accounts of other communities.
