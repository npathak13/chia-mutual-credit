# Mutual credit on Chia

**A group of people can run their own economy with this software. Members trade by balance. No member must buy money first.**

> **Status: research prototype.** It runs only in the Chia simulator. No one audited it. Real people did not use it. Do not use it in production.
> It has no connection to the Community Exchange System or to Komunitin.

## Contents

[Why this project exists](#why-this-project-exists) · [Disclosure](#disclosure) · [How this was made](#how-this-was-made) · [The idea in one example](#the-idea-in-one-example) · [What a community can do](#what-a-community-can-do) · [How it works](#how-it-works) · [Who can do what](#who-can-do-what) · [What is tested](#what-is-tested) · [Costs](#costs) · [Limits and open items](#limits-and-open-items) · [Choices and why](#choices-and-why) · [Notes for Chialisp authors](#notes-for-chialisp-authors) · [Komunitin](#komunitin) · [Sources](#sources) · [Run it](#run-it) · [Layout](#layout) · [License](#license)

## Why this project exists

The [Community Exchange System (CES)](https://www.community-exchange.org/) is an established network of trading groups. Members in a group trade goods and services with each other. They do not use national money. Each member has a balance. A trade moves units from one balance to another. This method is called mutual credit.

[Komunitin](https://github.com/community-exchange-network/komunitin) is the modern software of CES. Komunitin keeps the account balances on the [Stellar](https://stellar.org/) blockchain. A Stellar balance cannot go below zero. So Komunitin stores each negative balance in an indirect way. It stores the balance plus the credit limit, and it keeps the credit limit in its own database.

This started as a test of an idea. I read about CES and saw how its software records the balances. I thought that Chia could express the same rules in a more direct way. Chia lets a coin carry a signed number that can go below zero, and its network can enforce rules about that number. This repo is the test of that idea.

The result is a working model of the core rules, tested in the Chia simulator. It is not a plan to replace CES or Komunitin. There is no adapter for Komunitin. Its code is only studied here (see [Komunitin](#komunitin)).

## Disclosure

I used to work at Chia Network. I do not work there now. I am not affiliated with Chia Network, and this is not an official Chia project.

## How this was made

I directed the design. I told the AI which Chia features to use and how to solve each problem. The AI wrote the code and the documents, and it ran the code in the Chia simulator. Then I audited the code. I also checked the code and the results myself.

Every statement of fact in this README has a test or a source link. The README also lists what is not tested. No independent person has audited the code. AI output can copy material from its training data. I did not scan for this. I am responsible for what is published here.

## The idea in one example

A group of people agrees to trade with each other. Ana cuts Ben's grass. Ana gets 30 units. Ben loses 30 units. A unit is a record of who gave more and who got more. No member must buy units first. The balances of all members always add up to zero.

This project tests one question. Can a blockchain enforce the rules of such an economy? The project uses no token and no central bookkeeper.

## What a community can do

- **Join by invitation.** A small group of keepers admits each member. Every member starts at zero. No one can start with more. No one can make a false identity.
- **Trade by agreement.** A payment changes both balances in one step, or it changes neither. A member can ask for a payment in advance. The other person completes it later.
- **Set limits.** Each member has a limit below zero and a limit above zero. The community chooses its own rules. A member can make their own limits smaller at any time. The software never sets a limit past the balance of the member.
- **Stay a member.** A member renews from time to time. The keepers can pause an account at once. A paused account keeps its balance. The keepers cannot change a balance. The keepers cannot take from a member.
- **Control the keepers.** The keepers act together. They approve routine actions in a batch before the actions occur. Anyone can see what they approved.
- **Trade with other communities.** A purchase moves value in both communities at the same time, or in neither. The purchase can go through more than one community. Each community keeps its own unit. Each community decides how much risk it accepts.
- **Publish agreements.** The people named in a record sign it. No one can make a false record. A community can use the records when it sets limits.
- **Leave.** A member can close their account when the balance is zero.

A longer plain-language description of the economy is in [docs/economic-description.md](docs/economic-description.md).

### What this software is not

- It is not money. A unit has no interest. A member cannot change units into currency.
- It does not make people pay. It keeps the balances correct. The people decide if they pay a debt. A member can leave with a negative balance, and the software cannot stop this.
- It is not private. Anyone can see the balances and the trades.
- The keepers have real power. They admit members and they can pause accounts. The design limits this power and makes it visible. It does not remove it.
- It is an experiment. It was tested only in a computer simulation.

## How it works

Terms: a *keeper* is one of the signers of the community. A *unit* is one step of balance. *Cost* is the Chia measure of block space (see [Costs](#costs)).

### Accounts and payments

Each member account is a Chia *singleton*. A singleton is a coin that a new coin always replaces, so it keeps one identity. The coin holds one mojo (a trillionth of an XCH). This is only a carrier. The balance is a signed integer in the program of the account (a Chialisp puzzle). The balance does not depend on the value of the coin.

A payment is two spends in one bundle. The payer spends the debit half. The payee spends the credit half. Each half sends a Chia coin message (CHIP-25) to the other half. The message names the payer, the payee and the amount. The network accepts the bundle only if both messages match. Neither half works alone.

Each half checks these rules:

1. The amount is more than zero and less than 2^63.
2. The owner of the account signed the payment.
3. The new balance stays between the floor and the ceiling of the account.
4. The other half belongs to a real account of the same community. The account computes the expected puzzle hash of the other half from the state that the caller gives. A fake or changed account gives a different hash, and the messages do not match.
5. The account has not expired.
6. The account is the genuine singleton for its own ID (see Membership).

Each payment moves equal amounts in opposite directions. So the sum of all balances in a community stays zero. Every test checks this. Two payments between different accounts can settle in the same block. One account can be in one payment per block.

### Membership

The community has an enrollment *ticket*. A ticket is a one-mojo coin with a fixed program. Only a spend of a ticket can create an account. The spend needs the approval of the governance (see below). It also forces the new account to start with a balance of zero.

The ID of an account comes from the ticket by a chain of hashes. The program of the account checks this chain in every spend. A fake account has no ticket, so it cannot give the input of the chain. Its own spends fail. The account also checks that its ID matches the real singleton that holds it. This stops a fake account from claiming the ID of a real member.

An account has an expiry height. Every payment asserts that the account has not expired. Renewal moves the expiry. Not renewing ends the membership. The keepers can also set the expiry to a past height. This pauses the account at once. The balance stays.

The first design kept a list of all members in one community coin. Every payment had to spend that coin, so the whole community could do one payment per block. The cost also grew with the list. At about 3000 members, one payment would use nearly a whole block. The ticket design replaced it. Its payment cost does not depend on the number of members. The old design is in the git tag `v2-roster-baseline`.

### Governance

The governance is a singleton that holds a list of keys and a threshold. The tests use three of five. A set number of keys must sign every action. A key cannot count twice. The design follows the way Chia protects its own pre-farm (see [Sources](#sources)).

| Action | Who | Rule |
|---|---|---|
| approve | the quorum | signs messages that accounts and tickets accept; one spend can carry a limited number of messages; a minimum time between spends |
| rekey | the quorum | starts a change of keys and threshold; a window of blocks follows in which the quorum can cancel; then anyone can complete it |
| clawback | the quorum | cancels a rekey in the window |
| raise | the quorum plus one | one more key than the threshold raises the threshold by one at once; this also cancels a rekey |
| set-auth | the quorum | sets a Merkle root of pre-approved actions, a delegate key and a freeze key; this has no minimum time, so the quorum can revoke at once |

An approval is a message. It names the exact target account and its state, for example the old expiry. So a message works once. A replay fails, because the state changed. A foreign community cannot approve actions for this community. Accounts accept only messages from the governance of their own community.

### Pre-approved actions

The quorum does not need to be online for routine work. It signs one message, the Merkle root of a batch of actions. The batch holds renewals and limit changes. It can also hold *slots* for new members. Then:

- **Anyone** can run a pre-approved action. They show a proof that the action is in the batch. They need no signature.
- **The delegate key** can only give a slot to a member key. The slot fixes the terms. The delegate cannot change them. The delegate cannot do anything else.
- **The freeze key** can only pause an account. It cannot restore it. The quorum or a pre-approved renewal restores it.

A compromised delegate or freeze key can do little harm. The quorum can revoke both keys at once with one signed message. A pre-approved renewal contains the old expiry. So it cannot undo a later pause.

The batch tool (`src/mutual_credit/batch.py`) builds a batch and writes it as a text file. It builds the same root from the file. It also checks each action against the chain before the quorum signs. It finds old values that no longer match, limits that exclude a balance, limits above the cap, and unknown accounts.

### Credit limits

A community can set a *cap* on every limit. The cap is part of the identity of the community, so it cannot change. I recommend a cap. It is the only rule on the chain that limits how much credit a group of dishonest keepers can create. Choose a cap that is 10 to 100 times the largest limit you expect. A community can also choose no cap (set it to 2^63-1). The tests run both ways.

Rules for limits:

- The keepers can raise or lower limits. The new limits must contain zero and the current balance. So the keepers cannot push a balance out of its range.
- A member can make their own limits smaller with their own key. Only the keepers can make them larger.
- One governance spend can carry only a few approvals. With the minimum time between spends, this limits how much credit the keepers can create in a period.

*Policies* choose limits. A policy is an off-chain function that turns the history of an account into a proposal (`src/mutual_credit/policy.py`). There are four examples: the same limits for all, tiers by volume of trade, a limit that grows with volume, and an adjustment from trusted confirmations. A proposal goes through the batch tool. The chain enforces the rules above, whatever a policy returns.

### Trade between communities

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

### Records and DataLayer

People can publish records: offerings, agreements, confirmations and complaints. Each record names its parties by public key. Each party signs. An agreement needs both signatures. A confirmation needs the signature of the party that received the work. A complaint needs the signature of one party to the agreement. A fake or changed record fails its signatures, even if someone else committed it to a store.

A real Chia DataLayer store publishes the records (`src/mutual_credit/datalayer.py`). The store is a singleton. It holds the Merkle root of the records. The tests use the DataLayer puzzles and the DataLayer data store of Chia. A third party can check that a record is in the store. They read the root from the chain, and they check a proof of inclusion against it. Then they check the signatures. They can also read the full history of roots from the chain. Only the owner key can publish a new root. An old proof does not match a new root.

The community can use verified records when it sets limits. Only the other party of an agreement can confirm or dispute it. A self-statement does not count. Confirmations from untrusted issuers have no weight. The effect is limited. A signature shows that a key said something. It does not show that the work was good.

Not covered: the DataLayer service, the RPC, mirrors and file servers. They need a running node.

### Leaving and reading the chain

A member can close their account at a zero balance. The singleton ends. The closed ID cannot be used again. A member with a positive balance first pays it to another account. A member with a negative balance cannot close. The software cannot make anyone repay. The community decides what to do.

The indexer (`src/mutual_credit/indexer.py`) reads the state and the history of an account from chain data only. The first terms come from the enrollment ticket spend. The indexer applies each later spend. After each step it checks that the result matches the actual next coin. A mistake stops the indexer. It also refuses accounts of other communities.

## Who can do what

| Party | Can | Cannot |
|---|---|---|
| Quorum (keepers) | admit members, renew, pause, restore, change limits, change keys | change a balance; debit anyone; act with fewer keys than the threshold |
| Anyone | run actions that the quorum approved in a batch | do anything that is not in the batch |
| Delegate key | give slots to member keys, with the terms the quorum set | change the terms; use any quorum action |
| Freeze key | pause an account | restore it; create credit |
| A member | pay and receive within the limits; make their own limits smaller; close at zero | renew by themselves; make limits larger |

A group of dishonest keepers can still admit members up to the cap and pause accounts. The threshold raise does not stop an attacker who already has the threshold number of keys. It helps when the community suspects that fewer keys are compromised.

## What is tested

There are 28 automated tests: `python -m pytest tests -q`. Model tests use plain Python. They are not proof of consensus behavior. The consensus tests run in the Chia simulator (SpendSim). They are the source of truth. The tests report each refusal with the error code of the network. A passed test shows that the attack failed for the correct reason.

| Suite | What it covers |
|---|---|
| `test_bilateral` | the first two-member protocol (regression baseline) |
| `test_community` | payments, enrollment, governance, pre-approved actions, limits, expiry, many attacks |
| `test_intercommunity`, `test_multihop` | trades between two and three communities, hostile community |
| `test_owner_actions` | member tightens limits; closing |
| `test_batch_policy` | policy to batch to chain; the batch audit |
| `test_governance_raise` | the threshold raise |
| `test_datalayer` | records in a real DataLayer store on the simulator chain |
| `test_indexer`, `test_reorg` | state from chain data; one removed block |
| `tests/model` | policies, records, and the lint for compiler traps |

The attacks include:

- false members, accounts with a start balance, and accounts with other code
- one-sided, unequal or replayed payments
- bad or missing signatures
- broken limits
- a wrong number of signers, repeated keys, or keys out of order
- changed terms of a slot, and replay of a pre-approved action
- old keys after a rekey
- a foreign community
- broken links in a trade
- edited records, and a non-owner who updates a store
- a removed block

## Costs

Cost is the measure of Chia for block space. The limit is 11,000,000,000 per block. Chia charges 12,000 per byte of puzzle and solution. So the size of the program matters more than the work it does. The table shows the cost in the simulator.

| Operation | Cost |
|---|---|
| Payment between two accounts (this design) | about 101.6 million (about 108 in a block) |
| Payment in the first two-member design | about 85 million |
| Payment in the roster design with 3 members | about 137 million; it grows with the number of members |
| Enrollment of a member | about 100 to 130 million |
| Renewal or pause, approved by the quorum | about 140 to 175 million |
| Governance spend (rekey, clawback, complete) | about 55 to 60 million |
| Member tightens limits, or closes | about 105 million |
| Trade between two communities (4 spends) | about 300 million |
| Trade across three communities (6 spends) | about 478 million |
| DataLayer store: launch, then each root update | about 11 million, then about 36 million |

Rare actions live in a separate program, the *update puzzle*. An account holds only its hash. A spend that needs the program supplies it. So payments do not pay for code that they never run. This lowered the payment cost from about 120.6 to about 101.6 million.

## Limits and open items

- It runs only in a simulation. No one audited it. Real people did not use it.
- A one-block removal is tested. Competing forks, fee markets and heavy load are not. Repeated rewinds caused an error inside the simulator itself. An application must wait for confirmations.
- Balances and keys are public. Mutual credit often involves private information. This design does not hide it.
- A member needs a one-mojo coin and, on a busy network, a fee. So some XCH is needed somewhere. A server can supply it.
- Exchange rates between communities are agreed off-chain (see above). There is no routing.
- The governance has real power. It decides who joins and can pause accounts.
- The start state of the governance (keys, threshold, settings) is checked by the participants. No contract enforces it.
- A dishonest delegate that spends the governance coin all the time can make other actions wait. The quorum can revoke it. The race under load is not tested.
- A pre-approved renewal could work again if the quorum later sets the expiry back to the same old value.
- The prefarm design also has a slow rekey with fewer keys. It is not built here. The key list is plain, not a Merkle tree of key combinations.
- Real values for timelocks and caps are not chosen. The tests use very small values.
- DataLayer: the service, mirrors and file servers are not run. The documentation I read does not describe writer or delegate roles, only the owner.
- I read the Chia documentation through summaries in some cases. Check the numbers of the prefarm design against its source before you depend on them.

Not built, on purpose:

- **A token for settlement between communities.** I considered one. A token for each community can hold only positive amounts, so it cannot hold member balances. A token held only by gateways could use the existing Chia Offer and exchange tools. A community would mint it only against its own gateway account. This might be useful. The gateway trades already do the job, so I did not build it.
- **An adapter for Komunitin** (see below).

## Choices and why

- **Ticket and ancestry, not a member list.** A list in one coin limits the community to one payment per block, and its cost grows.
- **The approval names the target and its state, not its puzzle hash.** The puzzle hash of an account changes with every payment. A named state also makes each approval work once.
- **No power for the keepers to debit.** Komunitin lets an administrator pay for a member. Here the same needs are met by a half-signed payment: a member signs their half in advance and the other person completes it. A half-signed payment stops being valid when either account moves.
- **No online key that decides.** The first idea was a delegate with limits. The better design is that the quorum approves exact actions in advance and online keys only run them. The only exception is the freeze key, and it can only pause.
- **A cap, recommended.** See [Credit limits](#credit-limits).
- **Records carry the signatures of their parties.** Then the writer of a store cannot forge them.
- **Rare actions in a separate program.** See [Costs](#costs).

## Notes for Chialisp authors

These traps cost time. A test suite does not find them unless it also reads the output of the program.

- **A number can be a name.** In classic Chialisp, the literal `66` is the character `B`. A parameter that is called `B` replaces the number. The program then put the value of `B` where the opcode of `SEND_MESSAGE` belongs. The first payment of the early community design failed because of this. Do not use one-letter names. A lint test enforces it.
- **The literal `64` is `@`.** The compiler reads `@` as the whole environment, so `(list 64 X)` gives a list as an opcode. Write `(q . 64)`. The lint enforces it.
- **A tuple inside a tuple in a parameter list binds the wrong values.** Unpack one level at a time.
- **Look at the evaluated conditions of each new path.** Source that reads correctly can compile to something else.
- A test that only checks "not accepted" can pass for the wrong reason. The tests here check the exact error code.

## Komunitin

This comparison comes from the upstream code at commit `a20bc7d`. I read it. I did not run it.

- The database of Komunitin already stores a signed `balance` and a separate `creditLimit`. A comment says that the ledger holds `creditLimit + balance`, because a Stellar balance cannot be negative. On Chia the signed balance is stored directly.
- Komunitin is custodial. The server holds the member keys and signs for them. This design can work the same way. The server signs both halves.
- Komunitin lets an administrator pay for an account. This design does not (see [Choices and why](#choices-and-why)).
- The terms of use let a member close the account when the balance is zero or positive. The positive balance goes to an account that the member chooses. This design has the same rule, and a positive balance is first paid to another account.
- Top-ups are a payment provider flow (Mollie). The ledger part is an ordinary payment. Credit Commons is a protocol for transfers between different servers and systems. Neither is built here.
- Not built: the service for the Komunitin ledger interface, a TypeScript client, an event feed, and a run of the upstream tests. Some upstream tests import Stellar types, so they would need changes.

## Sources

- Chia pre-farm custody (the model for the governance): <https://docs.chia.net/guides/custody-tool-description>
- CHIP-0043, a standard structure for custody programs (MIPS): <https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0043.md>. It is a framework. It gives no ready recipe for limited keys.
- CHIP-0044, clawback: <https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0044.md>
- CHIP-0025, coin messages: <https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0025.md>
- "Secure the bag" (a commitment to a tree that anyone can unroll): <https://www.chia.net/2024/06/17/great-bitcoin-ideas-show-the-power-of-one-market-secure-the-bag/>. The pre-approved actions use the same pattern.
- Climate Action Data Trust, an example of DataLayer in use: <https://github.com/Chia-Network/cadt>
- Chia blockchain: <https://github.com/Chia-Network/chia-blockchain> · Chialisp: <https://chialisp.com/>
- Community Exchange System: <https://www.community-exchange.org/> · Komunitin: <https://github.com/community-exchange-network/komunitin> · Credit Commons: <https://creditcommons.net/>

Longer notes are in the [docs](docs/) folder: the [decision records](docs/decisions/) (one for each design choice, with the alternatives and the open risks), the [threat model](docs/threat-model.md), the [Komunitin analysis](docs/komunitin-integration.md) and the [research notes](docs/research/tiered-authority-options.md). The first designs are in the git tags `v1-baseline` and `v2-roster-baseline`.

## Run it

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
python -m pytest tests -q
python tests/consensus/test_community.py | grep -E '^PASS|rejected'
python tests/consensus/test_community.py --uncapped | grep -E '^PASS'
```

Tested with Python 3.14, chia-blockchain 2.7.6 and clvm_tools_rs 0.4.0. The test keys and test funds are for the simulator only.

## Layout

```
puzzles/include/        shared Chialisp helpers
puzzles/bilateral/      the first two-member protocol (regression baseline)
puzzles/community/      account, enrollment ticket, governance, update puzzle
src/mutual_credit/      simulator harness, limit policies, batch tool, records, DataLayer store, indexer
tests/model/            Python checks and the puzzle lint (not proof of consensus behavior)
tests/consensus/        Chia SpendSim tests, including the attack tests (the source of truth)
docs/                   longer notes: decision records, threat model, Komunitin analysis, research
```

## License

GNU Affero General Public License v3.0 only (`AGPL-3.0-only`). Komunitin uses the same license. See `LICENSE`. This project uses the Apache-2.0 libraries of Chia (`chia-blockchain`, `clvm`, `clvm_tools_rs`) but does not include them. They are compatible with AGPL-3.0.
