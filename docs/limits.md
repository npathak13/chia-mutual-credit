[Back to the README](../README.md)

# Limits and open items

- It runs only in a simulation. No one audited it. Real people did not use it.
- A one-block removal is tested. Competing forks, fee markets and heavy load are not. Repeated rewinds caused an error inside the simulator itself. An application must wait for confirmations.
- Balances and keys are public. Mutual credit often involves private information. This design does not hide it.
- A member needs a one-mojo coin and, on a busy network, a fee. So some XCH is needed somewhere. A server can supply it.
- Exchange rates between communities are agreed off-chain (see [Trade between communities](how-it-works.md#trade-between-communities)). There is no routing.
- The governance has real power. It decides who joins and can pause accounts.
- The start state of the governance (keys, threshold, settings) is checked by the participants. No contract enforces it.
- A dishonest delegate that spends the governance coin all the time can make other actions wait. The quorum can revoke it. The race under load is not tested.
- A pre-approved renewal could work again if the quorum later sets the expiry back to the same old value.
- The prefarm design also has a slow rekey with fewer keys. It is not built here. The key list is plain, not a Merkle tree of key combinations.
- Real values for timelocks and caps are not chosen. The tests use very small values.
- DataLayer: the service, mirrors and file servers are not run. The documentation I read does not describe writer or delegate roles, only the owner.
- I read the Chia documentation through summaries in some cases. Check the numbers of the prefarm design against its source before you depend on them.

Not built, on purpose:

- **A token for settlement between communities.** I considered one. A token for each community can hold only positive amounts, so it cannot hold member balances. A token held only by gateways could use the existing Chia Offer and exchange tools. A community would mint it only against its own gateway account. This might be useful. The gateway trades already do the job, so I did not build it.
- **An adapter for Komunitin** (see below).
