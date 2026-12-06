# ADR 0003: Admin key replaced by an m-of-n governance singleton

**Status:** implemented and SpendSim-verified. Amends ADR 0002 (the single admin key).

## Why
ADR 0002 and the adversarial review (docs/threat-model.md) showed one admin key could mint members and
freeze any account instantly. That is a single point of trust and of failure. Chia's own prefarm is the
precedent for removing it.

## Precedent: Chia prefarm custody
Source: https://docs.chia.net/guides/custody-tool-description,
https://docs.chia.net/custody/prefarm-audit-tutorial, repo https://github.com/Chia-Network/internal-custody.
(I read these through a summarising fetch, not the Chialisp source. Numbers below are as the docs state
them; the audit page's sample output labels a few timelocks differently from the description page, so
verify against the live configuration and `prefarm_inner.clsp` before relying on exact values.)
- A singleton whose inner puzzle enforces m-of-n BLS signatures (3-of-5 at launch, n=5), keys on offline HSMs.
- Actions gated by timelocks measured from the last action; withdrawals can be clawed back during a window;
  completion needs no signatures ("anyone"); rekey has its own timelock and clawback; a slow rekey path
  with fewer keys carries an extra penalty; a lock-level increase (m+1 keys) is immediate.
- Signing is offline: build the unsigned spend bundle, sign on each air-gapped key holder, aggregate, submit.
- Public configuration is auditable by recomputing the tree hash of the curried puzzle.

## What we built (`puzzles/community/governance.clsp`)
A governance singleton curried with `(GCFG PKS THRESHOLD PENDING)`. Its launcher id, module hash and config
hash are part of the community identity (inside every ticket and account CONFIG).
| Action | Authorization | Timelock |
|---|---|---|
| approve (batch of messages to targets) | exactly THRESHOLD of PKS | >= WT blocks since the last governance action |
| rekey start (new keys + threshold) | THRESHOLD of current keys | >= RT blocks since last action; READY = NOW + RC |
| rekey clawback | THRESHOLD of current keys | none |
| rekey complete | nobody (anyone) | height >= READY |
- Enrollment (ticket) and renewal/freeze (account) no longer verify a signature. They require a CHIP-25
  message from the governance singleton, pinned to its current puzzle hash, computed from its public
  state `(PKS THRESHOLD PENDING)` supplied in the solution. The message names the exact target puzzle hash and
  payload, and only exists in the bundle that spends the governance coin, so approvals cannot be replayed.
- Signers must be exactly THRESHOLD keys forming a subsequence of PKS, so one key cannot be counted twice
  (BLS aggregation would otherwise let one holder satisfy two identical conditions). Keysets must be
  distinct 48-byte keys with 1 <= threshold <= n.
- NOW is signer-supplied but pinned within SLACK blocks of the real height: backdating (to shorten the
  clawback window) is impossible; future-dating only delays.
- Payments are untouched: no governance coin on the payment path. Only enrollment/renewal/freeze serialize
  through governance, and one governance spend can approve many targets.

## Deviations from the prefarm design (deliberate, for scope)
- Key sets are an explicit list, not a Merkle root of key combinations. Fine for small n; a Merkle tree
  of combinations scales better and hides keys until used.
- Heights (blocks) instead of seconds, so SpendSim can test timelocks.
- No "slow rekey" with fewer keys. The immediate lock-level increase IS implemented (action 8, `tests/consensus/test_governance_raise.py`): THRESHOLD+1 signers raise
  the threshold by one at once and cancel any pending rekey. Clawback needs THRESHOLD keys.
- No separate withdrawal path: our governed actions are approvals, not custody of funds.
- Test parameters are tiny (WT=2, RT=3, RC=5 blocks). Production values need real thought (see below).

## Operations (not built; copy the prefarm workflow)
Key holders sign offline: build the unsigned bundle (governance spend + target spends), carry it to each
air-gapped signer, collect signatures, aggregate with BLS, then submit. Nothing in the puzzle needs online keys.

## Open risks
- THRESHOLD colluding or compromised keys can still enroll arbitrary members (unbacked credit) or freeze accounts;
  timelocks only rate-limit and only rekeys have a clawback. A cap on floor per enrollment and/or an enrollment
  clawback window should be designed in Milestone 4.
- Honest minority cannot stop a malicious rekey started by THRESHOLD keys (they cannot reach the clawback threshold). The threshold raise
  does NOT fix that: it needs THRESHOLD+1 signers, so an attacker holding THRESHOLD keys can only be outvoted if the honest side can supply
  all the remaining signatures, which it cannot. What the raise is for: when compromise of FEWER than THRESHOLD keys is suspected, a larger
  honest group can raise the bar before the attacker reaches it, and any rekey started in the meantime is cancelled.
- Governance singleton genesis (initial keys, threshold, config) is audited by participants, as in v1; no contract enforces it.
- Every governance action resets the spacing timer, so a key holder quorum (or anyone able to submit valid
  approvals) can occupy the timer; only THRESHOLD signers can spend the coin, so this is a quorum-only concern.
- Production timelocks must exceed the time key holders need to notice and respond (the prefarm uses weeks).
