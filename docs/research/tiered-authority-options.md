# Tiered authority: what Chia already offers (research notes)

Question: how do we let an online key do routine admin work without handing it the quorum's power?
Evidence quality is stated per item. Nothing here is built.

## Findings
1. **CHIP-0043 MIPS (Final, 2025)** https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0043.md
   A standard composition framework for inner puzzles: a nonce wrapper, a restriction runner, then either an MofN puzzle
   (Merkle root of N inner puzzles + threshold M; M of them are revealed) or a single member puzzle (a signature check or
   other authorization). Two restriction kinds: validators on the delegated puzzle hash, and validators on the conditions
   it returns; they can only raise, never emit conditions. It is a FRAMEWORK: the CHIP defines no timelock, hot-key or
   recovery restriction and gives no rekey procedure or two-tier example (read in full; confirmed absent).
2. **Chia Vaults** (chia-sdk-driver, `primitives/vault`, `primitives/mips`) https://docs.rs/chia-sdk-driver
   "A vault is a singleton whose inner puzzle is a MIPS custody puzzle." Members can be BLS, secp256k1, secp256r1,
   passkey or other singletons. The driver's restriction kinds are `MemberCondition`, `DelegatedPuzzleHash` and
   `DelegatedPuzzleWrapper`. NOT found in the files read: any recovery key, recovery timelock, spend limit,
   rate limit, or destination allow-list. Unread and likeliest to hold more: `internal_custody.rs`,
   `p2_conditions_or_singleton.rs`, `mips/m_of_n.rs`. The SDK book page returned 404.
3. **CHIP-0044 Clawback v2 (Final)** https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0044.md
   Optimistic pattern: a `p2_1_of_n` with Sender, Receiver and Push-through paths. The sender can reclaim before an
   `ASSERT_BEFORE` expiry; after it, ANYONE can push the coin through, but only to the receiver's pre-committed puzzle hash.
4. **Chia prefarm custody** (already used in ADR 0003): its "tiers" are about KEY CHANGES (standard rekey, slow rekey with
   fewer keys and extra delay, immediate lock-level increase), not about delegating routine actions.
5. **Chia DAO primitive**: alpha, docs say not for production; CHIP-0024 is Stagnant; known unresolved issues include
   proposal spam. It is token-weighted voting, not an operational delegate. Not a fit.

## What this implies
- Nobody has shipped a ready-made "bounded online key" restriction on Chia. Bounds must be built.
- Restrictions inspect conditions, and our approvals are opaque message hashes, so a restriction cannot read "how big".
  Bounds belong where the content is known (the receiver), as in the earlier proposal, or the action must be made
  reviewable instead of bounded.

## Options
A. **Receiver-enforced bounds** (earlier proposal): delegate approvals carry a class tag; ticket and update puzzle enforce
   DELEGATE_MAX, tighten-only and capped extension; governance enforces spacing and batch cap.
B. **Optimistic with veto** (Clawback v2 / prefarm withdrawal pattern): delegate actions are queued, a watcher key
   (even 1-of-N) or the quorum can veto within a window, and after the window anyone can push them through. No bound parsing,
   any action allowed; cost is latency (a new member waits the window) and queue state in the governance coin.
C. **A + B**: instant inside the small bounds, queued with veto beyond them.
D. **Orthogonal, recommended regardless**: re-host governance as a MIPS custody puzzle (singleton inner = MIPS). Gains a
   standard structure, hardware/passkey member types and existing tooling. It would also shrink what receivers must carry:
   today the full key list is in every ticket/update solution, a MIPS custody hash is one 32-byte value. Caveats: MIPS
   deliberately has no global state (our pending-rekey state would need a home); the reference drivers are Rust
   (chia-wallet-sdk), while our tested stack is Python/SpendSim; Python-binding coverage of vault/MIPS is unverified.
