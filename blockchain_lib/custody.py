"""Seed phrases, secret shares and threshold signing, taught in notebook 13.

Notebook 12 ended with one number holding everything: leak it and a thief
is you, lose it and nobody is. This module keeps that number safer:

- ``HDWallet``      -- one seed phrase, unlimited keys (the BIP-32/39 idea)
- ``split_secret``  -- Shamir's 2-of-3: cut a key so one piece reveals nothing
- ``reconstruct``   -- weld the pieces back together (the thing to avoid)
- ``ThresholdKey``  -- several devices sign together; the key never exists
- ``describe``      -- what a hardware wallet's own screen shows you

Notebook 13 defines these inline so the lesson reads in one place. Later
notebooks import this copy.

TEACHING CODE. Not audited, not for anybody's money.
"""

from __future__ import annotations

import json

from blockchain_lib.keys import (
    N,
    Point,
    Wallet,
    address_of,
    challenge,
    decode_point,
    encode_point,
    hash_to_scalar,
    point_add,
    point_mul,
    random_scalar,
)


class HDWallet:
    """One seed phrase, unlimited wallets. The idea behind BIP-32 and BIP-39.

    Real wallets pick 12 or 24 words from a fixed list of 2,048 and derive
    keys with HMAC-SHA512. Ours hashes the phrase. Same shape, less ceremony.
    """

    def __init__(self, name: str, seed_phrase: str) -> None:
        """Turn the phrase into a master secret. The phrase IS the wallet."""
        self.name = name
        self._master = hash_to_scalar("hd/master-seed", seed_phrase)

    def derive(self, index: int) -> Wallet:
        """Wallet number ``index``. Same phrase + same index = same key, forever."""
        child = hash_to_scalar("hd/child", self._master, index) or 1
        return Wallet(f"{self.name}#{index}", secret=child)


def split_secret(secret: int, threshold: int, holders: int) -> dict[int, int]:
    """Hide ``secret`` at x=0 of a random polynomial. Share i is f(i).

    With threshold 2 the polynomial is a straight line: f(x) = secret + a*x.
    """
    coefficients = [secret] + [random_scalar() for _ in range(threshold - 1)]
    return {
        i: sum(c * pow(i, power, N) for power, c in enumerate(coefficients)) % N
        for i in range(1, holders + 1)
    }


def lagrange_coefficient(i: int, signers: list[int]) -> int:
    """The weight that turns share i into its slice of f(0)."""
    numerator = denominator = 1
    for j in signers:
        if j != i:
            numerator = numerator * j % N
            denominator = denominator * (j - i) % N
    return numerator * pow(denominator, -1, N) % N


def reconstruct(shares: dict[int, int]) -> int:
    """Weld the key back together from enough shares. Read where the key now is."""
    signers = list(shares)
    return sum(lagrange_coefficient(i, signers) * s for i, s in shares.items()) % N


class KeyShareHolder:
    """One device. Holds one share. Never sees anyone else's."""

    def __init__(self, name: str, index: int, share: int) -> None:
        """Keep the share private, the way a ``Wallet`` keeps its secret."""
        self.name = name
        self.index = index
        self._share = share
        self._nonce: int | None = None

    def commit(self) -> str:
        """Round 1: pick a private signing nonce, publish only its point."""
        self._nonce = random_scalar()
        return encode_point(point_mul(self._nonce))

    def partial_sign(
        self, group_nonce: str, public_key: str, message: bytes, signers: list[int]
    ) -> int:
        """Round 2: s_i = k_i + e * weight_i * share_i. Uses ONLY my share."""
        if self._nonce is None:
            raise RuntimeError("commit() first.")
        e = challenge(decode_point(group_nonce), decode_point(public_key), message)
        weight = lagrange_coefficient(self.index, signers)
        partial = (self._nonce + e * weight * self._share) % N
        self._nonce = None  # one nonce, one signature: notebook 11's lesson
        return partial

    def __repr__(self) -> str:
        """Show the name only. The share never leaves the object."""
        return f"KeyShareHolder({self.name})"


class ThresholdKey:
    """A t-of-n key. A public key and an address like any wallet; no secret anywhere."""

    def __init__(self, names: list[str], threshold: int) -> None:
        """A trusted dealer makes a key, splits it, and forgets it at once."""
        secret = random_scalar()
        shares = split_secret(secret, threshold, len(names))
        self.public_key = encode_point(point_mul(secret))
        self.address = address_of(self.public_key)
        self.threshold = threshold
        self.holders = [
            KeyShareHolder(name, i, shares[i]) for i, name in enumerate(names, start=1)
        ]
        del secret, shares  # the dealer's moment of total power ends here

    def sign(self, message: bytes, participants: list[KeyShareHolder]) -> str:
        """Two rounds of messages between devices. Out pops an ordinary signature."""
        if len(participants) < self.threshold:
            raise ValueError(f"Need {self.threshold} holders, got {len(participants)}.")
        indices = [h.index for h in participants]
        group_nonce: Point = None
        for holder in participants:  # round 1: everyone shares a nonce point
            group_nonce = point_add(group_nonce, decode_point(holder.commit()))
        encoded = encode_point(group_nonce)
        s = (
            sum(  # round 2: everyone shares a partial; nobody shares a share
                h.partial_sign(encoded, self.public_key, message, indices)
                for h in participants
            )
            % N
        )
        return encoded + f"{s:064x}"  # the same 65-byte format Wallet.sign returns


def describe(message: bytes, contacts: dict[str, str]) -> str:
    """What a hardware wallet shows on its OWN screen: the decoded bytes.

    Notebook 12's messages are named JSON fields, so a device can read them
    back. Addresses it does not know are shown as UNKNOWN ADDRESS.
    """
    fields = json.loads(message)
    to = contacts.get(str(fields.get("to")), "UNKNOWN ADDRESS")
    what = fields.get("token_id", fields.get("amount", "?"))
    return f"{fields['action']} {what} -> {to}"
