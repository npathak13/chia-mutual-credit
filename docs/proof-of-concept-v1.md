# Proof of concept: consensus-enforced bilateral mutual credit (v1)

Git tag: `v1-baseline` (commit ce428fa). Puzzle: `puzzles/bilateral/account.clsp`.
Test: `tests/consensus/test_bilateral.py` (run against Chia SpendSim).

## What it shows
Two participants each hold a one-mojo singleton. The mojo only carries state; the economic
balance is a signed integer inside the curried inner puzzle and is independent of XCH value.
Both start at 0. No token is acquired beforehand.

A payment of 30 moves the pair from (0, 0) to (-30, +30): the obligation and the matching credit
are created in the same atomic spend bundle, and A + B = 0 always.

## What consensus enforces (each verified in SpendSim)
| Property | Mechanism | Check |
|---|---|---|
| Atomic reciprocal update | debit spend SENDs, credit spend RECEIVEs a CHIP-25 puzzle-to-puzzle message (mode 0x12) | `debit-only`, `credit-only` rejected |
| Amount agreement | amount is part of the message hash | `mismatch` rejected |
| Counterparty authenticity | message is bound to the peer's full singleton puzzle hash, derived from shared config + peer balance | `wrong-peer-state` rejected |
| Authorization | AGG_SIG_ME by each party (binds coin id + network) | `wrong-key` rejected |
| Credit limits | per-account floor/ceiling checked on the next balance | 71 over limit rejected; exact boundary (90) accepted, then +1 rejected |
| Valid amounts | 0 < amount < 2^63 | 0 and -1 rejected |
| Reverse payments | roles are symmetric | B pays A 20 accepted |

## Honest limits
- Fixed two-member roster, immutable limits, bilateral only (v2 addresses membership).
- Both sides must sign even incoming payments; no unattended receiving.
- Genesis is verified by the participants, not enforced by a genesis contract.
- Simulator only: funding puzzle is anyone-can-spend and keys are deterministic. Unaudited.
- Reference-model tests show arithmetic, not consensus; SpendSim is the evidence.

## Reproduce
    git checkout v1-baseline && python test_model.py && python test_sim.py
or on main: `pytest tests/consensus/test_bilateral.py -s`
