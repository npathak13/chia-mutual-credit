# Mutual credit on Chia

**A way for a group of people to run their own economy by keeping score, with no money to buy first.**

When Ana mows Ben's lawn for 30 units, Ana's balance goes up by 30 and Ben's goes down by 30. Nobody had to hold any units beforehand: the
units are a running record of who has given more than they have received. Across the whole group the balances always add up to zero.
This project explores whether the rules of such an economy can be enforced directly by a blockchain (Chia), with no token and no central
bookkeeper.

> **Status: research prototype.** Tested only in Chia's local simulator. Not audited, never run by real people, not production software.
> Not affiliated with the Community Exchange System or Komunitin.

## What a community could do with it
- **Join by invitation.** A small group of keepers (say three of five trusted people) admits members. Everyone starts at zero; nobody can be
  admitted with a head start, and an identity cannot be made up.
- **Trade by agreement.** A payment is agreed by both people and happens in one step: one balance goes down, the other goes up by the same amount,
  or nothing happens. A member can send a payment request in advance for the other person to complete.
- **Set limits.** Each member has a limit on how far below zero they can go and how far above. The community chooses its own rules, a member can
  lower their own limits any time, and the software never moves a limit past someone's balance.
- **Stay in good standing.** Membership is renewed from time to time; the keepers can pause an account immediately. A paused account keeps its
  balance. The keepers cannot change anyone's balance or take from anyone.
- **Keep the keepers honest.** Keepers act together, routine actions are approved in batches ahead of time, and anyone can see what was approved.
- **Trade with other communities.** A purchase across communities moves value in both at once, or neither, through one hop or several. Each
  community keeps its own unit and sets how much exposure to the other it accepts.
- **Publish who agreed to what.** Agreements, confirmations and complaints are signed by the people they name, so nobody can forge them, and a
  community can weigh them when it sets limits.
- **Leave.** A member can close their account at a zero balance.

### What it is not
It is **not money** (no interest, no cash-out, units are a record among people who trust each other). It **does not force anyone to pay**: it
keeps an honest score. It is **not private**: balances and trades are public. The keepers hold real power: the design bounds and exposes it, it
does not remove it. And it is an **experiment**.

**Read the full plain-language description: [docs/economic-description.md](docs/economic-description.md)**

## What has been shown
Everything below is verified in simulation, with the attacks as important as the successes (28 tests; every rejection is reported with the
network's own error code, so a pass means it failed for the intended reason): forged members, unbalanced or one-sided payments, over-limit trades,
bad signatures, replays, a hostile community, broken multi-hop trades, edited records, a rewound block.
Details, trust model and costs: [docs/overview.md](docs/overview.md) and [docs/threat-model.md](docs/threat-model.md).

## For technical readers
Each member account is a Chia singleton coin carrying a signed balance in its program; payments are two halves tied together by Chia's
coin messages; membership is proved by ancestry from an approved enrollment; governance is an m-of-n signing group modelled on how Chia's own
pre-farm is secured, with pre-authorised batches so routine work needs no discretionary key; records are published through a real Chia DataLayer
store. Each design decision, with its alternatives and open risks, is an ADR in [docs/decisions/](docs/decisions/).

```
puzzles/include/        shared Chialisp helpers
puzzles/bilateral/      the original two-member protocol (regression baseline, tag v1-baseline)
puzzles/community/      account, enrollment ticket, governance, delegated update puzzle
src/mutual_credit/      simulator harness, credit-limit policies, batch tool, records, DataLayer store, chain indexer
tests/model/            pure-Python checks, puzzle lint (not consensus evidence)
tests/consensus/        Chia SpendSim tests, including the adversarial suites (the source of truth)
docs/                   economic description, overview, ADRs, threat model, Komunitin analysis, research notes
```

### Run it
```
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.lock && pip install -e '.[dev]'
python -m pytest tests -q
python tests/consensus/test_community.py | grep -E '^PASS|rejected'
```
Python 3.14, chia-blockchain 2.7.6, clvm_tools_rs 0.4.0. Test keys and funding are for the simulator only.

### Open
The optional token for inter-community settlement (not built; see ADR 0009), the DataLayer service/mirrors (need a running node), an independent
audit, and any adapter to existing software (analysed in docs/komunitin-integration.md, deliberately not built).

## License
GNU Affero General Public License v3.0 only (`AGPL-3.0-only`), the same license Komunitin uses. See `LICENSE`. This project depends on, but does
not include, Chia's Apache-2.0 libraries (`chia-blockchain`, `clvm`, `clvm_tools_rs`), which are compatible with AGPL-3.0 use.
