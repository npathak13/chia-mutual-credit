# ADR 0010: Inter-community trades through gateway accounts (implemented, SpendSim-verified)

**Status:** implemented as a prototype (`tests/consensus/test_intercommunity.py`, `src/mutual_credit/fixture.py`). Implements the
gateway-only baseline from ADR 0009. No token is involved. The voucher-CAT option in ADR 0009 is NOT built.

## What was built
Two independent communities (each with its own governance, ticket, members) in one simulator. Each community holds a gateway account;
a trade from alice (X) to bob (Y) is one bundle of four spends:
`alice -> gX` (a normal payment inside X) and `gY -> bob` (a normal payment inside Y), with different amounts for the exchange rate
(100 X-units became 50 Y-units in the test).
Atomicity: each local pair is already atomic (CHIP-25 messages). The two pairs are tied together with `ASSERT_CONCURRENT_SPEND`:
alice's debit asserts bob's coin is spent in the same block, and gY's debit asserts gX's coin is. That closes a cycle
(alice -> bob -> gY -> gX -> alice), so all four spends happen or none does. The link is inside each signer's signed message,
so it cannot be stripped or changed. Linked legs are a new operation (OP 3) in the hash-pinned update puzzle, so ordinary payments
did not get bigger.

## Results
- Each community still sums to zero separately after the trade (X: -100/+100, Y: -50/+50); a reverse trade moves the balances back.
- Rejected, with the network's own error: only the X leg; only the Y leg; either gateway leg without its partner; a link pointing at
  the wrong coin; a signature that does not cover the link actually used; stripping the link; a direct payment between members of
  different communities (accounts only recognise peers of their own community); a trade beyond the destination gateway's floor
  (exposure limit).
- Cost: a four-spend cross-community trade is about 300M mempool units (about 3x a local payment), because three of the four spends
  reveal the 3 KB update puzzle. About 36 per block cost budget.

## Findings worth knowing
- A second compiler trap of the ADR 0001 kind: the literal `64` (ASCII `@`) is read as the whole environment, so the opcode came out as
  a list. Fixed with `(q . 64)`; the lint now forbids a bare 64. Nested destructuring also mis-bound; fixed by destructuring one level at a time.

## Limits and open questions
- The payer's signature binds the payee's COIN but not the amount the payee receives, so the exchange rate is agreed off-chain and
  enforced only by each leg's signer. A quote that binds both amounts in the payer's signature is a straightforward extension.
- Exposure limits are the gateways' credit limits; adjusting them uses each community's own governance. No policy for setting rates,
  limits or funding gateways exists yet.
- Multi-hop is implemented and tested (`tests/consensus/test_multihop.py`): a trade across three communities is six spends in three local pairs, tied
  into one cycle of links, and any missing leg or broken link rejects the whole bundle. Cost: about 478M (about 23 per block budget). Discovery and
  routing are off-chain and not built.
- A hostile community (its own governance, signing as usual) cannot renew, freeze, re-limit or enroll into another community's accounts: receivers only
  accept approval messages from their own governance. Tested.
- The linked legs need the counterparties' coin ids at signing time, so concurrent activity on a gateway account in the same block can
  make a trade fail and need a retry.
