# Mutual credit on Chia

**A group of people can run their own economy with this software. Members trade by balance. No member must buy money first.**

> **Status: research prototype.** It runs only in the Chia simulator. No one audited it. Real people did not use it. Do not use it in production.
> It has no connection to the Community Exchange System or to Komunitin.

## Why this project exists

The [Community Exchange System (CES)](https://www.community-exchange.org/) is an established network of trading groups. Members in a group trade goods and services with each other. They do not use national money. Each member has a balance. A trade moves units from one balance to another. This method is called mutual credit.

[Komunitin](https://github.com/community-exchange-network/komunitin) is the modern software of CES. Komunitin keeps the account balances on the [Stellar](https://stellar.org/) blockchain. A Stellar balance cannot go below zero. So Komunitin stores each negative balance in an indirect way. It stores the balance plus the credit limit, and it keeps the credit limit in its own database.

This started as a test of an idea. I read about CES and saw how its software records the balances. I thought that Chia could express the same rules in a more direct way. Chia lets a coin carry a signed number that can go below zero, and its network can enforce rules about that number. This repo is the test of that idea.

The result is a working model of the core rules, tested in the Chia simulator. It is not a plan to replace CES or Komunitin. There is no adapter for Komunitin. Its code is only studied here ([docs/komunitin-integration.md](docs/komunitin-integration.md)).

## Disclosure

I used to work at Chia Network. I do not work there now. I am not affiliated with Chia Network, and this is not an official Chia project.

## How this was made

I used AI tools to write most of the code, the tests and the documents in this repo. Every claim in the documents has a test or a source link. The documents also list what is not tested. No independent person has audited the code. AI output can copy material from its training data. I did not scan for this. I am responsible for what is published here.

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

### What this software is not

It is not money. A unit has no interest and a member cannot change units into currency. It does not make people pay. It is not private: anyone can see the balances and the trades. The keepers have real power. The design limits this power and makes it visible, but it does not remove it. It is an experiment.

**Read the full description: [docs/economic-description.md](docs/economic-description.md)**

## What is tested

The tests run in a simulation. They test attacks as much as normal use. There are 28 automated tests. The software reports each refusal with the error code of the network. A passed test shows that the attack failed for the correct reason.

The attacks include: false members, one-sided payments, payments over a limit, bad signatures, repeated payments, a hostile community, broken trades between communities, changed records and a removed block.

For details, read [docs/overview.md](docs/overview.md) and [docs/threat-model.md](docs/threat-model.md).

## For technical readers

- Each member account is a Chia singleton coin. The coin holds a signed balance in its program.
- A payment has two halves. Chia coin messages tie the two halves together.
- A member proves membership with the history (ancestry) of an approved enrollment.
- The governance is a group of signers (m of n). It follows the design that Chia uses to protect its own pre-farm. The group approves routine work in batches ahead of time. No online key has free choice.
- A real Chia DataLayer store publishes the records.

Each design decision is an ADR in [docs/decisions/](docs/decisions/). Each ADR lists the alternatives and the open risks.

```
puzzles/include/        shared Chialisp helpers
puzzles/bilateral/      the first two-member protocol (regression baseline, tag v1-baseline)
puzzles/community/      account, enrollment ticket, governance, update puzzle
src/mutual_credit/      simulator harness, limit policies, batch tool, records, DataLayer store, chain indexer
tests/model/            Python checks and puzzle lint (not proof of consensus behavior)
tests/consensus/        Chia SpendSim tests, including the attack tests (the source of truth)
docs/                   economic description, overview, ADRs, threat model, research notes
```

### Run the tests

```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
python -m pytest tests -q
python tests/consensus/test_community.py | grep -E '^PASS|rejected'
```

Tested with Python 3.14, chia-blockchain 2.7.6 and clvm_tools_rs 0.4.0. The test keys and test funds are for the simulator only.

### Open items

- An optional token for settlement between communities. Not built. See ADR 0009.
- The DataLayer service and mirrors. They need a running node.
- An independent audit.
- An adapter for existing software. Analyzed in docs/komunitin-integration.md. Not built.

## Links

- Community Exchange System: <https://www.community-exchange.org/>
- Komunitin (source code, AGPL-3.0): <https://github.com/community-exchange-network/komunitin>
- Credit Commons (a protocol for transfers between different servers and systems): <https://creditcommons.net/>
- Chia blockchain (source code): <https://github.com/Chia-Network/chia-blockchain>
- Chialisp (the language of Chia coin programs): <https://chialisp.com/>
- Chia coin messages (CHIP-25): <https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0025.md>
- How Chia protects its pre-farm (the model for the governance here): <https://docs.chia.net/guides/custody-tool-description>
- Climate Action Data Trust (an example of DataLayer in use): <https://github.com/Chia-Network/cadt>

## License

GNU Affero General Public License v3.0 only (`AGPL-3.0-only`). Komunitin uses the same license. See `LICENSE`. This project uses the Apache-2.0 libraries of Chia (`chia-blockchain`, `clvm`, `clvm_tools_rs`) but does not include them. They are compatible with AGPL-3.0.
