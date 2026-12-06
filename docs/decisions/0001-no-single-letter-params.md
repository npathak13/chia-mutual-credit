# ADR 0001: No single-letter identifiers in Chialisp

**Status:** accepted. **Found by:** inspecting evaluated CLVM output of the failing v2 `trade(b,a,30)`.

## Symptom
Community payment spend was rejected with `INVALID_CONDITION`.

## Cause
Classic Chialisp has no separate integer type: the literal `66` is the atom `0x42`, which is also
the symbol `B`. `community.clsp` had a parameter `B` (receiver ID), so `(list 66 18 MSG PH)`
compiled to `(list <receiver-id> 18 MSG PH)`: a 32-byte atom as a condition opcode.
Minimal repro: `(mod (A B) (list (list 66 18 A)))` returns `((B-value 18 A-value))`.
v1 had no single-letter parameters, so it was unaffected. The literals 65-69 (A-E, e.g.
SEND/RECEIVE_MESSAGE = 66/67) and 88/76/82 (X/L/R) are the dangerous ones here.

## Decision
- Parameters are multi-character (`ARG1`, `SENDER`, ...). Consensus logic was not changed.
- `tests/model/test_puzzle_lint.py` fails on any single-character identifier in `puzzles/`.
- Negative SpendSim tests print the rejection reason. "Not SUCCESS" alone would have hidden this
  bug, since every attack was "rejected" while the honest path was also broken. Each attack must
  differ from the passing bundle by one change and fail with the expected error class.

## Addendum: more of the same class
- Literal `64` is ASCII `@`, which classic Chialisp resolves to the whole environment, so `(list 64 X)` produced a LIST as
  the condition opcode (found when the singleton wrapper failed with "= used on list"). Opcode 64 (ASSERT_CONCURRENT_SPEND)
  is written `(q . 64)`; `test_no_bare_at_sign_opcode` enforces it.
- Nested destructuring (a tuple inside a tuple in a defun parameter list) compiled but bound the wrong values. Destructure
  one level at a time.
General lesson: inspect the evaluated conditions of every new puzzle path; do not trust that source that reads correctly compiled correctly.
