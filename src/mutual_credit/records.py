"""Self-authenticating economic records (the content that would be published in a DataLayer-style store).

Design (see docs/how-it-works.md, "Records and DataLayer"): the party who WRITES a store cannot forge a record, because each record carries the BLS
signatures of the parties it names. A store provides ordering, availability and a Merkle root; authenticity comes from
the signatures. Records never create or move credit; they are evidence that the credit-limit policy MAY weigh
(src/mutual_credit/policy.py), and a verified signature proves only that the named key said it, not that work was done.

Keys are '<kind>|<id>' and values are canonical JSON, the pattern CADT uses. The Merkle commitment here has the SHAPE of a
DataLayer proof of inclusion but is NOT compatible with DataLayer's hashing; an adapter is future work.
"""
import hashlib
import json
from dataclasses import dataclass, field

from chia_rs import AugSchemeMPL, G1Element, G2Element

from .batch import build_tree, lh, verify_proof
from .policy import Attestation

DOMAIN = b"mc/record/v1"

# who must sign each kind of record (roles are fields of the body naming a public key, hex)
REQUIRED = {
    "offering": ["provider"],
    "agreement": ["provider", "requester"],        # both parties commit to the terms
    "fulfilment": ["requester"],                   # the party who RECEIVED attests the work was delivered
    "dispute": ["complainant"],                    # either party, naming an agreement
    "participation": ["member"],                   # a member's own statement; weak evidence
}


def canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def record_id(kind: str, body: dict) -> str:
    return hashlib.sha256(kind.encode() + b"|" + canonical(body)).hexdigest()


def message(kind: str, body: dict) -> bytes:
    return DOMAIN + hashlib.sha256(kind.encode() + b"|" + canonical(body)).digest()


@dataclass
class Record:
    kind: str
    body: dict
    sigs: dict = field(default_factory=dict)       # role -> hex signature

    @property
    def id(self) -> str:
        return record_id(self.kind, self.body)

    @property
    def key(self) -> str:
        return f"{self.kind}|{self.id}"

    def sign(self, role: str, sk) -> "Record":
        assert self.body[role] == bytes(sk.get_g1()).hex(), "signing key does not match the named party"
        self.sigs[role] = bytes(AugSchemeMPL.sign(sk, message(self.kind, self.body))).hex()
        return self

    def to_json(self) -> str:
        return json.dumps({"kind": self.kind, "body": self.body, "sigs": self.sigs}, sort_keys=True)

    @staticmethod
    def from_json(text: str) -> "Record":
        d = json.loads(text)
        return Record(d["kind"], d["body"], d["sigs"])


def verify_record(rec: Record, known_keys: set, records: dict = None) -> list:
    """Return a list of problems; empty means every required signature is valid and the signer is a known member.
    `known_keys` is the set of member public keys (hex) taken from enrolled accounts on chain.
    `records` (key -> Record) lets cross-record references be checked."""
    problems = []
    roles = REQUIRED.get(rec.kind)
    if roles is None:
        return [f"unknown kind {rec.kind!r}"]
    msg = message(rec.kind, rec.body)
    for role in roles:
        pk_hex = rec.body.get(role)
        sig_hex = rec.sigs.get(role)
        if not pk_hex or not sig_hex:
            problems.append(f"missing {role} signature")
            continue
        if pk_hex not in known_keys:
            problems.append(f"{role} key is not a known member")
        try:
            ok = AugSchemeMPL.verify(G1Element.from_bytes(bytes.fromhex(pk_hex)), msg,
                                     G2Element.from_bytes(bytes.fromhex(sig_hex)))
        except Exception:
            ok = False
        if not ok:
            problems.append(f"invalid {role} signature")
    if rec.kind in ("fulfilment", "dispute") and records is not None:
        ref = records.get("agreement|" + str(rec.body.get("agreement")))
        if ref is None:
            problems.append("references an agreement that is not in the store")
        else:
            parties = {ref.body["provider"], ref.body["requester"]}
            if rec.kind == "fulfilment":
                # only the party who RECEIVED the work can attest it was delivered
                if rec.body.get("requester") != ref.body["requester"]:
                    problems.append("fulfilment must be signed by the agreement's requester")
            elif rec.body.get("complainant") not in parties:
                problems.append("signer is not a party to the referenced agreement")
    return problems


class RecordStore:
    """An in-memory stand-in for one DataLayer store: key/value pairs with a Merkle root and proofs of inclusion."""
    def __init__(self):
        self.kv = {}

    def put(self, rec: Record):
        self.kv[rec.key] = rec.to_json()

    def _sorted(self):
        return sorted(self.kv.items())

    def root(self) -> bytes:
        items = self._sorted()
        return build_tree([lh(hashlib.sha256(k.encode() + b"=" + v.encode()).digest()) for k, v in items])[0] if items else b""

    def prove(self, key: str):
        items = self._sorted()
        idx = [k for k, _ in items].index(key)
        leaves = [lh(hashlib.sha256(k.encode() + b"=" + v.encode()).digest()) for k, v in items]
        return build_tree(leaves)[1](idx)

    @staticmethod
    def verify(key: str, value: str, proof, root: bytes) -> bool:
        return verify_proof(lh(hashlib.sha256(key.encode() + b"=" + value.encode()).digest()), proof, root)


def attestations_for(member_pk_hex: str, store: RecordStore, known_keys: set, trusted: set) -> list:
    """Turn VERIFIED records about a member into policy attestations. Only the counterparty of an agreement can vouch
    for or dispute the other side; a party's own statements about themselves, unsigned or unknown-key records, and
    issuers outside the operator's trusted set are ignored."""
    records = {k: Record.from_json(v) for k, v in store.kv.items()}
    out = []
    for rec in records.values():
        if rec.kind not in ("fulfilment", "dispute") or verify_record(rec, known_keys, records):
            continue
        agreement = records["agreement|" + rec.body["agreement"]]
        provider, requester = agreement.body["provider"], agreement.body["requester"]
        issuer = rec.body["requester"] if rec.kind == "fulfilment" else rec.body["complainant"]
        subject = provider if issuer == requester else requester
        if subject != member_pk_hex or issuer == subject:
            continue
        out.append(Attestation(bytes.fromhex(issuer), "fulfilled" if rec.kind == "fulfilment" else "disputed",
                               weight_ok=issuer in trusted))
    return out
