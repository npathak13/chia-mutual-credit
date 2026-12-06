[Back to the README](../README.md)

# Tests and costs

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
