[Back to the README](../README.md)

# Choices and why

- **Ticket and ancestry, not a member list.** A list in one coin limits the community to one payment per block, and its cost grows.
- **The approval names the target and its state, not its puzzle hash.** The puzzle hash of an account changes with every payment. A named state also makes each approval work once.
- **No power for the keepers to debit.** Komunitin lets an administrator pay for a member. Here the same needs are met by a half-signed payment: a member signs their half in advance and the other person completes it. A half-signed payment stops being valid when either account moves.
- **No online key that decides.** The first idea was a delegate with limits. The better design is that the quorum approves exact actions in advance and online keys only run them. The only exception is the freeze key, and it can only pause.
- **A cap, recommended.** See [Credit limits](how-it-works.md#credit-limits).
- **Records carry the signatures of their parties.** Then the writer of a store cannot forge them.
- **Rare actions in a separate program.** See [Costs](tests-and-costs.md#costs).
