"""Nullifiers and a small, real zero-knowledge proof, taught in notebook 16.

Notebook 15's ``NaiveMixer`` was secure but not private: withdrawing showed
which leaf was yours. This module keeps the tree and changes the proof:

- ``Note``              -- what a depositor keeps: two secrets, n and s
- ``branch_holds``      -- the verifier's two equations for one leg
- ``simulate_branch``   -- forge a leg with no secret (if you choose e first)
- ``prove`` / ``verify_withdrawal`` -- "one of these deposits is mine"
- ``PrivateMixer``      -- ``NaiveMixer`` with that proof and a nullifier set

The proof is a Fiat-Shamir OR-proof. It is real and zero-knowledge, but it
grows with the pool. Production systems use a zk-SNARK, which also proves
the Merkle path, at a near-constant size. We use curve-point commitments
instead of SHA-256 ones because our tiny proof system can only do algebra
on points; a SNARK can prove facts about SHA-256 directly.

Notebook 16 defines these inline so the lesson reads in one place.

TEACHING CODE. Not audited, not for anybody's money.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import count
from typing import override

from blockchain_lib.accounts import AccountLedger
from blockchain_lib.keys import (
    G,
    N,
    P,
    Point,
    decode_point,
    encode_point,
    hash_to_scalar,
    point_add,
    point_mul,
    random_scalar,
)
from blockchain_lib.merkle import MerkleTree
from blockchain_lib.privacy import AlreadySpentError, InvalidProofError, NaiveMixer


def hash_to_point(label: str) -> Point:
    """A curve point that nobody knows the key to: hash a label until x fits."""
    for counter in count():
        x = hash_to_scalar(label, counter)
        try:
            return decode_point("02" + f"{x:064x}")
        except ValueError:  # about half of all x values have no point above them
            continue
    raise AssertionError("unreachable")


H = hash_to_point("mixer/H")  # a second generator: it hides s
J = hash_to_point("mixer/J")  # a third generator: it makes nullifiers


def negate(point: Point) -> Point:
    """The mirror image of a point: subtracting is adding the mirror."""
    return None if point is None else (point[0], (P - point[1]) % P)


@dataclass(frozen=True)
class Note:
    """What a depositor keeps. Lose it and the deposit can never be withdrawn."""

    n: int  # the nullifier secret
    s: int  # the blinding secret

    @property
    def commitment(self) -> str:
        """The leaf: n*G + s*H. Hides n completely, because of s."""
        return encode_point(point_add(point_mul(self.n, G), point_mul(self.s, H)))

    @property
    def nullifier(self) -> str:
        """The spend label: n*J. The same every time, and unlinkable to the leaf."""
        return encode_point(point_mul(self.n, J))


def new_note() -> Note:
    """Two fresh random secrets."""
    return Note(random_scalar(), random_scalar())


@dataclass(frozen=True)
class Branch:
    """One leg of the proof: commitments A and B, challenge e, responses z1, z2."""

    A: str
    B: str
    e: int
    z1: int
    z2: int

    def __repr__(self) -> str:
        """Keep block previews short."""
        return f"Branch({self.A[:8]}..)"


def branch_holds(commitment: str, nullifier: str, b: Branch) -> bool:
    """The verifier's check for ONE leg. Two equations, all public."""
    C, Nf = decode_point(commitment), decode_point(nullifier)
    left_1 = point_add(point_mul(b.z1, G), point_mul(b.z2, H))
    right_1 = point_add(decode_point(b.A), point_mul(b.e, C))
    left_2 = point_mul(b.z1, J)
    right_2 = point_add(decode_point(b.B), point_mul(b.e, Nf))
    return left_1 == right_1 and left_2 == right_2


def simulate_branch(commitment: str, nullifier: str, e: int) -> Branch:
    """Forge a leg with NO secret. Possible only if you get to choose e first."""
    C, Nf = decode_point(commitment), decode_point(nullifier)
    z1, z2 = random_scalar(), random_scalar()
    A = point_add(
        point_add(point_mul(z1, G), point_mul(z2, H)), negate(point_mul(e, C))
    )
    B = point_add(point_mul(z1, J), negate(point_mul(e, Nf)))
    return Branch(encode_point(A), encode_point(B), e, z1, z2)


def fiat_shamir(
    pool: list[str], nullifier: str, legs: list[tuple[str, str]], context: str
) -> int:
    """The challenge nobody gets to choose: a hash of everything on the table."""
    flat = [x for leg in legs for x in leg]
    return hash_to_scalar("mixer/withdraw", context, nullifier, *pool, *flat)


def prove(note: Note, pool: list[str], context: str) -> list[Branch]:
    """Prove "one of these is mine" without saying which. Forge all the others."""
    mine = pool.index(note.commitment)
    nullifier = note.nullifier
    legs = {
        j: simulate_branch(c, nullifier, random_scalar())
        for j, c in enumerate(pool)
        if j != mine
    }
    a, b = random_scalar(), random_scalar()  # the real leg's private nonces
    real_A = encode_point(point_add(point_mul(a, G), point_mul(b, H)))
    real_B = encode_point(point_mul(a, J))
    commitments = [
        (real_A, real_B) if j == mine else (legs[j].A, legs[j].B)
        for j in range(len(pool))
    ]
    e_total = fiat_shamir(pool, nullifier, commitments, context)
    e_mine = (e_total - sum(leg.e for leg in legs.values())) % N  # forced on us
    legs[mine] = Branch(
        real_A, real_B, e_mine, (a + e_mine * note.n) % N, (b + e_mine * note.s) % N
    )
    return [legs[j] for j in range(len(pool))]


def verify_withdrawal(
    pool: list[str], nullifier: str, proof: list[Branch], context: str
) -> bool:
    """Every leg holds, and the challenges add up to the hash. That is all."""
    if len(proof) != len(pool):
        return False
    if not all(branch_holds(c, nullifier, b) for c, b in zip(pool, proof)):
        return False
    e_total = fiat_shamir(pool, nullifier, [(b.A, b.B) for b in proof], context)
    return sum(b.e for b in proof) % N == e_total


class PrivateMixer(NaiveMixer):
    """Notebook 15's tree. The proof goes zero-knowledge; nullifiers stop doubles."""

    def __init__(
        self, address: str, ledger: AccountLedger, denomination: float
    ) -> None:
        """The same mixer, plus every root it has ever had."""
        super().__init__(address, ledger, denomination)
        self.known_roots: set[str] = set()

    @staticmethod
    def canonical(point: str) -> str:
        """One spelling per point. Hex allows capitals; a nullifier must not."""
        try:
            return encode_point(decode_point(point))
        except ValueError as error:
            raise InvalidProofError("Not a valid curve point.") from error

    @override
    def deposit(
        self, commitment: str, nonce: int, public_key: str, signature: str
    ) -> int:
        """The same deposit, with a real point as the leaf, and remember the root."""
        commitment = self.canonical(commitment)  # checked before any money moves
        index = super().deposit(commitment, nonce, public_key, signature)
        self.known_roots.add(self.root)
        return index

    def withdraw_context(self, recipient: str) -> str:
        """Bind the proof to THIS contract and THIS recipient."""
        return f"{self.address}|{recipient}"

    @override
    def withdraw(  # type: ignore[override]  # no secret, no leaf: a proof instead
        self, recipient: str, nullifier: str, pool: list[str], proof: list[Branch]
    ) -> bool:
        """Prove "one of the pool is mine", publish a nullifier, get paid."""
        nullifier = self.canonical(nullifier)  # "02AB.." and "02ab.." are one point
        if MerkleTree(pool).root not in self.known_roots:
            raise InvalidProofError("That pool does not match any root on-chain.")
        if nullifier in self.spent:
            raise AlreadySpentError("Nullifier already used: this deposit is spent.")
        context = self.withdraw_context(recipient)
        if not verify_withdrawal(pool, nullifier, proof, context):
            raise InvalidProofError("The zero-knowledge proof did not verify.")
        self.spent.add(nullifier)
        return self.ledger.contract_transfer(self, recipient, self.denomination)
