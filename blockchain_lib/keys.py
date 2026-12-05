"""Keys, signatures, wallets and a signed NFT, taught in notebook 11.

Notebook 11 defines these inline so the lesson reads in one place. Later
notebooks import this copy. The curve is secp256k1, the one Bitcoin and
Ethereum use, written out in pure Python so every line of the maths is on
the page. Signatures are Schnorr signatures, the scheme Bitcoin adopted
with Taproot.

TEACHING CODE. Not constant-time, not audited, not for anybody's money.
"""

from __future__ import annotations

import hashlib
import random
import secrets
from typing import override

from blockchain_lib.merkle import sha256
from blockchain_lib.nft import NFTCollection, NotTheOwnerError

# The curve y^2 = x^3 + 7 over a 256-bit prime field (secp256k1, SEC 2).
P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)

Point = tuple[int, int] | None  # None is "the point at infinity", the curve's zero

_rng: random.Random = secrets.SystemRandom()


def seed_randomness(seed: int | None) -> None:
    """Make every random draw repeatable, for a lesson. ``None`` restores the OS.

    A seeded generator is a predictable generator. Real keys made this way
    belong to whoever guesses the seed.
    """
    global _rng
    _rng = secrets.SystemRandom() if seed is None else random.Random(seed)


def random_scalar() -> int:
    """A random number from 1 to N - 1: the raw material of a private key."""
    return _rng.randrange(1, N)


def point_add(a: Point, b: Point) -> Point:
    """Add two curve points. The only primitive everything else uses."""
    if a is None:
        return b
    if b is None:
        return a
    (x1, y1), (x2, y2) = a, b
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if a == b:
        slope = 3 * x1 * x1 * pow(2 * y1, -1, P) % P
    else:
        slope = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (slope * slope - x1 - x2) % P
    return (x3, (slope * (x1 - x3) - y1) % P)


def point_mul(k: int, point: Point = G) -> Point:
    """Compute k * point by double-and-add. Easy forwards, hopeless backwards."""
    result, addend = None, point
    k %= N
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result


def encode_point(point: Point) -> str:
    """Compress a point to 33 bytes of hex: a parity byte, then x."""
    if point is None:
        raise ValueError("Cannot encode the point at infinity.")
    x, y = point
    # For each x the curve has two y values, y and P - y. One is even, one odd,
    # so one byte saying which is enough to rebuild y later.
    return ("02" if y % 2 == 0 else "03") + f"{x:064x}"


def decode_point(encoded: str) -> Point:
    """Reverse ``encode_point``: recover y from x with a modular square root."""
    raw = bytes.fromhex(encoded)
    if len(raw) != 33 or raw[0] not in (2, 3):
        raise ValueError("Not a compressed secp256k1 point.")
    x = int.from_bytes(raw[1:], "big")
    # y^2 = x^3 + 7, so take a square root mod P. Because P % 4 == 3, raising
    # to (P + 1) // 4 does it in one step.
    y = pow((x**3 + 7) % P, (P + 1) // 4, P)
    if (y * y - x**3 - 7) % P != 0:  # no root exists: no point has this x
        raise ValueError("x is not on the curve.")
    if y % 2 != raw[0] % 2:  # we got the mirror image; flip to the y asked for
        y = P - y
    return (x, y)


def hash_to_scalar(*parts: bytes | str | int | Point) -> int:
    """Hash any mix of bytes, text, numbers and points down to one number."""
    digest = hashlib.sha256()
    for part in parts:
        if part is None or isinstance(part, tuple):  # a point: its 33 bytes
            data = bytes.fromhex(encode_point(part))
        elif isinstance(part, int):  # a number: 32 bytes
            data = part.to_bytes(32, "big")
        elif isinstance(part, str):  # text: its UTF-8 bytes
            data = part.encode()
        else:
            data = part
        # Feed the length first, so ("ab", "c") and ("a", "bc") hash differently.
        digest.update(len(data).to_bytes(4, "big") + data)
    return int.from_bytes(digest.digest(), "big") % N  # % N: a valid hop count


def address_of(public_key: str) -> str:
    """Derive an address: notebook 3's ``sha256`` of the public key, cut to 20 bytes.

    We hash the key's hex text. Ethereum hashes the raw key bytes with
    Keccak-256 and keeps the last 20 bytes. Same idea, different blender.
    """
    return "0x" + sha256(public_key)[:40]


def challenge(nonce_point: Point, public_point: Point, message: bytes) -> int:
    """The challenge e = H(R, P, m). Change one byte of m and e changes completely."""
    return hash_to_scalar(nonce_point, public_point, message)


def schnorr_sign(secret: int, message: bytes, _unsafe_nonce: int | None = None) -> str:
    """Sign ``message``. Returns R (33 bytes) followed by s (32 bytes), as hex.

    The nonce k comes from hashing the secret with the message, so two
    different messages can never share one. ``_unsafe_nonce`` exists only
    so notebook 11 can show what happens when they do. Leave it alone.
    """
    k = _unsafe_nonce or hash_to_scalar("nonce", secret, message) or 1
    nonce_point = point_mul(k)
    e = challenge(nonce_point, point_mul(secret), message)
    s = (k + e * secret) % N
    return encode_point(nonce_point) + f"{s:064x}"


def verify(public_key: str, message: bytes, signature: str) -> bool:
    """Check s*G == R + e*P. Uses only public things. Never the secret."""
    try:
        public_point = decode_point(public_key)
        nonce_point = decode_point(signature[:66])
        s = int(signature[66:], 16)
    except (ValueError, IndexError):
        return False
    e = challenge(nonce_point, public_point, message)
    return point_mul(s) == point_add(nonce_point, point_mul(e, public_point))


class Wallet:
    """A keyring, not a purse. Holds one secret; signs on request.

    No balances, no tokens, no history. Those live on-chain.
    """

    def __init__(self, name: str, secret: int | None = None) -> None:
        """Generate (or adopt) a private key for ``name``."""
        self.name = name
        self._secret = secret or random_scalar()
        self.public_key = encode_point(point_mul(self._secret))
        self.address = address_of(self.public_key)

    def sign(self, message: bytes) -> str:
        """Sign exactly these bytes. The wallet does not read them. Remember that."""
        return schnorr_sign(self._secret, message)

    def __repr__(self) -> str:
        """Show the public parts only. The secret never leaves the object."""
        return f"Wallet({self.name}, address={self.address[:10]}..)"


class InvalidSignatureError(PermissionError):
    """The signature does not match this public key and these exact bytes."""


class SignedNFT(NFTCollection):
    """Notebook 10's collection, asking for ID. Owners are addresses.

    Only ``transfer`` changes. ``mint`` and ``sell`` still take a typed
    ``caller``; notebook 12 finishes the job.
    """

    def transfer_message(self, token_id: int, to: str) -> bytes:
        """The exact bytes the owner signs to move ``token_id`` to ``to``."""
        return f"{self.address}: move #{token_id} to {to}".encode()

    @override
    def transfer(  # type: ignore[override]  # `caller` is gone. That is the point.
        self, token_id: int, to: str, public_key: str, signature: str
    ) -> None:
        """Move a token only if the owner's key signed this exact move."""
        owner = self.owner_of(token_id)
        if address_of(public_key) != owner:  # question 1: is this the owner's key?
            raise NotTheOwnerError("That public key does not belong to the owner.")
        message = self.transfer_message(token_id, to)
        if not verify(public_key, message, signature):  # question 2: did it sign THIS?
            raise InvalidSignatureError("Signature does not match key and message.")
        if not to:
            raise ValueError("A transfer needs a recipient.")
        self._owners[token_id] = to
