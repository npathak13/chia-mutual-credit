# ADR 0011: Owner-signed tightening and account closing (implemented, SpendSim-verified)

Tests: `tests/consensus/test_owner_actions.py`. Both live in the hash-pinned update puzzle (ADR 0005), so payments did not get bigger.

## Tighten (OP 4)
A member can reduce their OWN exposure with their own key, no governance: new floor >= old floor, new ceiling <= old ceiling,
floor <= 0 <= ceiling, and the balance must stay inside. Rejected in tests: loosening either side, a limit that excludes the balance,
a positive floor, a negative ceiling, a non-owner signature. Payments immediately respect the new limits.
This covers the safe half of Komunitin's `updateMaximumBalance` (lowering the ceiling) and also lets a member lower their own
borrowing limit. NOT covered: a member RAISING their own maximum balance back up to a community-set bound; that would need a second
"community bound" field next to the personal limit. Raising still goes through governance (ADR 0004).

## Close (OP 5)
Matches Komunitin's rule (accounts close at zero or positive balance; a positive balance is moved to a chosen account first):
here the balance must be exactly zero, so a member with a positive balance pays it to another account with an ordinary payment
and then closes. Closing is owner-signed and melts the singleton with the standard melt condition; the 1-mojo carrier is not
returned (it becomes a fee). Rejected in tests: a non-zero balance and a non-owner signature. After closing, the account cannot be
paid and its ID is permanently dead (a returning member needs a new enrollment).
Open: a negative balance cannot close; consensus cannot force repayment, so what a community does about a departing debtor remains a
policy and legal matter (Komunitin's terms say duties from earlier exchanges continue after closure).
