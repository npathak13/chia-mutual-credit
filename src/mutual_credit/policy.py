"""Reference credit-limit policies (off-chain). A policy turns an account's observable history into
PROPOSED limits; the governance quorum signs proposals and the account puzzle enforces the hard
invariants regardless of what a policy returns (|limit| <= MAX_CREDIT, floor <= 0 <= ceiling,
floor <= balance <= ceiling). Policies are examples to swap, not protocol rules.

Two kinds of input are kept apart on purpose:
  * verifiable facts derivable from the chain: balance, payment volume, account age;
  * attestations: signed claims by identified parties about real-world activity. They are evidence a
    policy MAY weigh; they are never proof that work was done.
"""
from dataclasses import dataclass, field
from typing import Callable, Sequence


@dataclass(frozen=True)
class Attestation:
    issuer: bytes          # public key of the attesting party
    kind: str              # e.g. "fulfilled", "disputed"
    weight_ok: bool = True # whether the policy's operator trusts this issuer


@dataclass(frozen=True)
class AccountStats:
    balance: int
    volume: int = 0                 # total units paid + received (chain-verifiable)
    age_blocks: int = 0             # blocks since enrollment (chain-verifiable)
    attestations: Sequence[Attestation] = field(default_factory=tuple)


Policy = Callable[[AccountStats, int], "tuple[int, int]"]   # (stats, max_credit) -> (floor, ceil)


def clamp_limits(floor: int, ceil: int, balance: int, max_credit: int) -> "tuple[int, int]":
    """Apply the on-chain invariants to any proposal so it is always acceptable to the puzzle."""
    floor = max(min(floor, 0, balance), -max_credit)
    ceil = min(max(ceil, 0, balance), max_credit)
    return floor, ceil


def fixed(floor: int = -100, ceil: int = 100) -> Policy:
    """Everyone gets the same limits (what CES-style communities often start with)."""
    return lambda s, m: clamp_limits(floor, ceil, s.balance, m)


def tiers(steps: Sequence["tuple[int, int]"]) -> Policy:
    """steps = [(min_volume, limit), ...] ascending: more verified trading history, larger symmetric limit."""
    def policy(s: AccountStats, m: int):
        limit = 0
        for min_volume, lim in steps:
            if s.volume >= min_volume:
                limit = lim
        return clamp_limits(-limit, limit, s.balance, m)
    return policy


def turnover(fraction: float = 0.5, base: int = 20) -> Policy:
    """Limit = base + fraction x verified volume: credit follows demonstrated activity."""
    def policy(s: AccountStats, m: int):
        limit = int(base + fraction * s.volume)
        return clamp_limits(-limit, limit, s.balance, m)
    return policy


def attested(inner: Policy, bonus: int = 20, penalty: int = 40, max_adjust: int = 60) -> Policy:
    """Adjust another policy's limits by attestations from issuers the operator trusts. The adjustment is
    bounded, and only floors (credit extended TO the member) move; ceilings are left to the inner policy."""
    def policy(s: AccountStats, m: int):
        floor, ceil = inner(s, m)
        net = 0
        for a in s.attestations:
            if a.weight_ok:
                net += bonus if a.kind == "fulfilled" else -penalty if a.kind == "disputed" else 0
        net = max(-max_adjust, min(max_adjust, net))
        return clamp_limits(floor - net, ceil, s.balance, m)
    return policy
