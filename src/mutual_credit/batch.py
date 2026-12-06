"""Build, serialise and audit the quorum's pre-authorised batches (see docs/how-it-works.md, "Pre-approved actions").

A batch is a list of single-use approvals (renewals, limit changes, enrollment slots). The quorum signs only its
Merkle root, so before signing they must be able to re-derive the root from a human-readable file and check every
item against the current chain state. `audit` does that and returns a list of problems (empty = acceptable).
Leaf hash = sha256(1, leaf); node hash = sha256(2, left, right); an odd node is carried up unchanged.
These must match puzzles/community/governance.clsp exactly (the consensus tests execute batches built here).
"""
import hashlib
import json
from dataclasses import dataclass

from chia.types.blockchain_format.program import Program


def lh(x: bytes) -> bytes:
    return hashlib.sha256(b"\x01" + x).digest()


def nh(a: bytes, b: bytes) -> bytes:
    return hashlib.sha256(b"\x02" + a + b).digest()


def build_tree(leaves):
    levels = [list(leaves)]
    while len(levels[-1]) > 1:
        cur, nxt = levels[-1], []
        for i in range(0, len(cur), 2):
            nxt.append(nh(cur[i], cur[i + 1]) if i + 1 < len(cur) else cur[i])
        levels.append(nxt)

    def proof(idx):
        out = []
        for lvl in levels[:-1]:
            sib = idx ^ 1
            if sib < len(lvl):
                out.append([1 if sib < idx else 0, lvl[sib]])
            idx //= 2
        return out
    return levels[-1][0], proof


def verify_proof(leaf: bytes, proof, root: bytes) -> bool:
    h = leaf
    for side, sibling in proof:
        h = nh(sibling, h) if side else nh(h, sibling)
    return h == root


def msg_renew(a_id, old, new):
    return Program.to([b"mc/renew/v3", a_id, old, new]).get_tree_hash()


def msg_limits(a_id, floor, ceil, new_floor, new_ceil):
    return Program.to([b"mc/limits/v3", a_id, floor, ceil, new_floor, new_ceil]).get_tree_hash()


def leaf_slot(a_id, floor, ceil, expiry):
    return lh(Program.to([b"slot", a_id, floor, ceil, expiry]).get_tree_hash())


@dataclass(frozen=True)
class Item:
    kind: str          # "renew" | "limits" | "slot"
    params: tuple      # sorted (key, value) pairs; ids are hex strings

    def p(self):
        return dict(self.params)

    def leaf(self) -> bytes:
        q = self.p()
        i = bytes.fromhex(q["id"])
        if self.kind == "renew":
            return lh(msg_renew(i, q["old"], q["new"]))
        if self.kind == "limits":
            return lh(msg_limits(i, q["floor"], q["ceil"], q["new_floor"], q["new_ceil"]))
        if self.kind == "slot":
            return leaf_slot(i, q["floor"], q["ceil"], q["expiry"])
        raise ValueError(self.kind)

    def message(self) -> bytes:
        """The 32-byte message the governance puzzle emits for `execute` (renew/limits only)."""
        q = self.p()
        i = bytes.fromhex(q["id"])
        if self.kind == "renew":
            return msg_renew(i, q["old"], q["new"])
        if self.kind == "limits":
            return msg_limits(i, q["floor"], q["ceil"], q["new_floor"], q["new_ceil"])
        raise ValueError("slots are assigned by the delegate, not executed as messages")


def item(kind, **params):
    return Item(kind, tuple(sorted(params.items())))


class Batch:
    def __init__(self, items):
        self.items = list(items)
        self.root, self._proof = build_tree([it.leaf() for it in self.items])

    def proof(self, i):
        return self._proof(i)

    def to_json(self) -> str:
        return json.dumps({"root": self.root.hex(),
                           "items": [{"kind": it.kind, **it.p()} for it in self.items]}, indent=2)

    @staticmethod
    def from_json(text: str) -> "Batch":
        d = json.loads(text)
        items = [item(x.pop("kind"), **x) for x in d["items"]]
        b = Batch(items)
        if b.root.hex() != d["root"]:
            raise ValueError("root in file does not match its items")
        return b


def audit(batch: Batch, state: dict, max_credit: int, spent_slots=()):
    """Check every item against current state. `state` maps account id (hex) -> dict(expiry, floor, ceil, balance)."""
    problems = []
    for n, it in enumerate(batch.items):
        q, tag = it.p(), f"item {n} ({it.kind})"
        acct = state.get(q.get("id"))
        if it.kind == "slot":
            if q["id"] in spent_slots:
                problems.append(f"{tag}: slot already used")
            if not (q["floor"] <= 0 <= q["ceil"] and -max_credit <= q["floor"] and q["ceil"] <= max_credit):
                problems.append(f"{tag}: terms outside the community cap or not containing zero")
            if q["expiry"] <= 0:
                problems.append(f"{tag}: bad expiry")
            continue
        if acct is None:
            problems.append(f"{tag}: unknown account")
            continue
        if it.kind == "renew":
            if q["old"] != acct["expiry"]:
                problems.append(f"{tag}: old expiry {q['old']} does not match the chain ({acct['expiry']})")
            if q["new"] <= 0:
                problems.append(f"{tag}: bad new expiry")
        elif it.kind == "limits":
            if (q["floor"], q["ceil"]) != (acct["floor"], acct["ceil"]):
                problems.append(f"{tag}: old limits do not match the chain")
            nf, nc = q["new_floor"], q["new_ceil"]
            if not (nf <= 0 <= nc and nf <= acct["balance"] <= nc):
                problems.append(f"{tag}: new limits must contain zero and the balance ({acct['balance']})")
            if nf < -max_credit or nc > max_credit:
                problems.append(f"{tag}: new limits exceed the community cap")
    return problems
