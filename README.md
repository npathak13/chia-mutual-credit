# Mutual credit on Chia

**A group of people can run their own economy with this software. Members trade by balance. No member must buy money first.**

> **Status: research prototype.** It runs only in the Chia simulator. No one audited it. Real people did not use it. Do not use it in production.
> It has no connection to the Community Exchange System or to Komunitin.

## Contents

[Why this project exists](#why-this-project-exists) · [How this was made](#how-this-was-made) · [The idea in one example](#the-idea-in-one-example) · [What a community can do](#what-a-community-can-do) · [How it works](#how-it-works) · [Who can do what](#who-can-do-what) · [What is tested](#what-is-tested) · [Run it](#run-it) · [More documents](#more-documents) · [License](#license)

## Why this project exists

The [Community Exchange System (CES)](https://www.community-exchange.org/) is an established network of trading groups. Members in a group trade goods and services with each other. They do not use national money. Each member has a balance. A trade moves units from one balance to another. This method is called mutual credit.

[Komunitin](https://github.com/community-exchange-network/komunitin) is the modern software of CES. Komunitin keeps the account balances on the [Stellar](https://stellar.org/) blockchain. A Stellar balance cannot go below zero. So Komunitin stores each negative balance in an indirect way. It stores the balance plus the credit limit, and it keeps the credit limit in its own database.

This started as a test of an idea. I read about CES and saw how its software records the balances. I thought that Chia could express the same rules in a more direct way. Chia lets a coin carry a signed number that can go below zero, and its network can enforce rules about that number. This repo is the test of that idea.

The result is a working model of the core rules, tested in the Chia simulator. It is not a plan to replace CES or Komunitin. There is no adapter for Komunitin. Its code is only studied here (see [docs/komunitin-integration.md](docs/komunitin-integration.md)).

## How this was made

I used to work at Chia Network, so I know the technology. I do not work there now, and this is not an official Chia project.

I directed the design. I told the AI which Chia primitives to use and how to solve each problem. The AI wrote the code and the documents, and it ran the code in the Chia simulator. Then I audited the code. I also checked the code and the results myself.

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

The full description is in [docs/how-it-works.md](docs/how-it-works.md). This is the short form.

- **Accounts and payments.** Each member account is a Chia singleton coin that holds a signed balance. A payment is two spends in one bundle. Each spend sends a coin message ([CHIP-25](https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0025.md)) to the other. The network accepts the bundle only if both messages match. [More](docs/how-it-works.md#accounts-and-payments)
- **Membership.** Only an approved enrollment ticket can create an account. The ID of the account comes from the ticket by a chain of hashes, so a fake account cannot prove membership. [More](docs/how-it-works.md#membership)
- **Governance.** A group of keepers (the tests use three of five) signs the actions. The design follows the way Chia protects its own pre-farm. [More](docs/how-it-works.md#governance)
- **Pre-approved actions.** The keepers sign a batch of routine actions ahead of time. Anyone can run them. No online key decides anything. [More](docs/how-it-works.md#pre-approved-actions)
- **Credit limits.** The keepers can change limits. They cannot push a balance out of its range. A member can make their own limits smaller. [More](docs/how-it-works.md#credit-limits)
- **Trade between communities.** One bundle moves value in two or more communities at the same time, or in none. No token is used. [More](docs/how-it-works.md#trade-between-communities)
- **Records.** Agreements, confirmations and complaints carry the signatures of their parties. A real Chia DataLayer store publishes them. [More](docs/how-it-works.md#records-and-datalayer)
- **Leaving.** A member closes the account at a zero balance. [More](docs/how-it-works.md#leaving-and-reading-the-chain)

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

There are 28 automated tests. The model tests use plain Python. The consensus tests run in the Chia simulator (SpendSim), and they are the source of truth. Each refusal is reported with the error code of the network. So a passed test shows that the attack failed for the correct reason. Attacks include false members, one-sided or replayed payments, bad signatures, broken limits, wrong signers, old keys after a rekey, a hostile community, broken trades, edited records and a removed block.

Costs: a payment between two accounts uses about 101.6 million cost units (the limit of a block is 11 billion).

Details: [docs/tests-and-costs.md](docs/tests-and-costs.md). What is not tested or not built: [docs/limits.md](docs/limits.md).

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
docs/                   longer notes (see the list below)
```

## More documents

| Document | What it holds |
|---|---|
| [How it works](docs/how-it-works.md) | the full description of every part |
| [Tests and costs](docs/tests-and-costs.md) | the test suites, the attacks and the cost of each operation |
| [Limits and open items](docs/limits.md) | what is not tested, what is not built, and the known risks |
| [Design choices](docs/design-choices.md) | why each choice was made |
| [Notes for Chialisp authors](docs/chialisp-notes.md) | compiler traps that cost time |
| [Sources](docs/sources.md) | the Chia documents and CHIPs behind the design |
| [Komunitin analysis](docs/komunitin-integration.md) | how this compares with the upstream code, method by method |
| [Threat model](docs/threat-model.md) | every attack tried and its result |
| [Decision records](docs/decisions/) | one record for each design decision, with the alternatives |
| [Economic description](docs/economic-description.md) | the economy in plain terms, with no technology |
| [Research notes](docs/research/tiered-authority-options.md) | what exists on Chia for limited keys |

## License

GNU Affero General Public License v3.0 only (`AGPL-3.0-only`). Komunitin uses the same license. See `LICENSE`. This project uses the Apache-2.0 libraries of Chia (`chia-blockchain`, `clvm`, `clvm_tools_rs`) but does not include them. They are compatible with AGPL-3.0.
