"""Nonces, chain IDs and the end of the typed caller, taught in notebook 12.

Notebook 11's ``SignedNFT`` asks for ID but has no memory, so a genuine
signature can be submitted twice. This module adds the memory:

- ``NonceGate``    -- one counter per account; each signature works once
- ``ChainGate``    -- a ``NonceGate`` that also signs the chain's name
- ``GatedNFT``     -- notebook 11's ``SignedNFT`` behind a gate, with
  ``mint``, ``transfer`` and ``sell`` all signed
- ``SignedLedger`` -- notebook 8's ``TokenLedger``, moved only by signature

Notebook 12 defines these inline so the lesson reads in one place. Later
notebooks import this copy.

TEACHING CODE. Not audited, not for anybody's money.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Decimal
from typing import override

from blockchain_lib.keys import InvalidSignatureError, SignedNFT, address_of, verify
from blockchain_lib.mempool import Network
from blockchain_lib.nft import NFTCollection, NotTheOwnerError, TokenMetadata
from blockchain_lib.stablecoin import Blockchain, TokenLedger


class ReplayError(PermissionError):
    """A genuine signature, presented with a nonce that is already used up."""


class NonceGate:
    """The chain's memory: one counter per account. Each signature works once."""

    def __init__(self) -> None:
        """Start every account at nonce 0."""
        self._nonces: dict[str, int] = {}

    def nonce_of(self, account: str) -> int:
        """The nonce ``account`` must put in its next signed message."""
        return self._nonces.get(account, 0)

    def payload(self, action: str, **fields: object) -> bytes:
        """The exact bytes a signer signs: named fields, sorted, as JSON."""
        body = {"action": action, **fields}
        return json.dumps(body, sort_keys=True).encode()  # notebook 1's sort_keys

    def check(
        self, owner: str, public_key: str, message: bytes, signature: str, nonce: int
    ) -> None:
        """Three questions. Is it the owner's key? Did it sign THIS? Is it fresh?"""
        if address_of(public_key) != owner:  # question 1, from notebook 11
            raise NotTheOwnerError("That public key does not belong to the owner.")
        if not verify(public_key, message, signature):  # question 2, from notebook 11
            raise InvalidSignatureError("Signature does not match key and message.")
        expected = self.nonce_of(owner)
        if nonce != expected:  # question 3, new: has this number been used?
            raise ReplayError(f"nonce {nonce} presented, expected {expected}.")

    def consume(self, account: str) -> None:
        """Use up the account's nonce. Call only after the action succeeded."""
        self._nonces[account] = self.nonce_of(account) + 1


class ChainGate(NonceGate):
    """A ``NonceGate`` that also writes the chain's name into every message."""

    def __init__(self, chain: Blockchain) -> None:
        """Remember which chain this gate guards. Its name is the chain ID."""
        super().__init__()
        self.chain = chain

    @override
    def payload(self, action: str, **fields: object) -> bytes:
        """The same bytes as before, plus the chain's name."""
        return super().payload(action, chain_id=self.chain.name, **fields)


class GatedNFT(SignedNFT):
    """Notebook 11's ``SignedNFT``, with a memory. No typed ``caller`` is left.

    ``creator`` and every owner are addresses. ``mint``, ``transfer`` and
    ``sell`` each take a public key, a signature and a nonce, and each goes
    through the gate's three questions.
    """

    def __init__(
        self, address: str, creator: str, gate: NonceGate, royalty_bps: int = 500
    ) -> None:
        """The same collection, plus a gate that remembers every nonce."""
        super().__init__(address, creator, royalty_bps)
        self.gate = gate

    def mint_message(self, to: str, metadata: TokenMetadata, nonce: int) -> bytes:
        """The exact bytes the creator signs to mint ``metadata`` to ``to``."""
        return self.gate.payload(
            "nft.mint",
            contract=self.address,
            to=to,
            metadata=asdict(metadata),
            nonce=nonce,
        )

    @override
    def transfer_message(  # type: ignore[override]  # it gained a nonce
        self, token_id: int, to: str, nonce: int
    ) -> bytes:
        """Notebook 11's message as named fields, plus the owner's nonce."""
        return self.gate.payload(
            "nft.transfer", contract=self.address, token_id=token_id, to=to, nonce=nonce
        )

    def sell_message(
        self, token_id: int, to: str, price_eth: Decimal, nonce: int
    ) -> bytes:
        """The exact bytes the owner signs to sell ``token_id`` at this price."""
        return self.gate.payload(
            "nft.sell",
            contract=self.address,
            token_id=token_id,
            to=to,
            price_eth=str(price_eth),
            nonce=nonce,
        )

    @override
    def mint(  # type: ignore[override]  # `caller` is gone
        self,
        to: str,
        metadata: TokenMetadata,
        nonce: int,
        public_key: str,
        signature: str,
    ) -> int:
        """Mint, if the signer signed this exact mint and is the creator."""
        signer = address_of(public_key)
        message = self.mint_message(to, metadata, nonce)
        self.gate.check(signer, public_key, message, signature, nonce)
        token_id = super().mint(to, metadata, caller=signer)  # proven, not typed
        self.gate.consume(signer)
        return token_id

    @override
    def transfer(  # type: ignore[override]  # it gained a nonce
        self, token_id: int, to: str, nonce: int, public_key: str, signature: str
    ) -> None:
        """Move a token, if its owner signed this exact move with a fresh nonce."""
        message = self.transfer_message(token_id, to, nonce)
        self._signed_move(token_id, to, nonce, public_key, signature, message)

    @override
    def sell(  # type: ignore[override]  # `caller` is gone
        self,
        token_id: int,
        to: str,
        price_eth: Decimal,
        nonce: int,
        public_key: str,
        signature: str,
    ) -> dict[str, str | int | Decimal]:
        """Notebook 10's sale, signed: quote the split, then move the token."""
        creator, royalty = self.royalty_info(token_id, price_eth)
        if price_eth == 0:
            raise ValueError("Use transfer for a gift; sale price must be positive.")
        message = self.sell_message(token_id, to, price_eth, nonce)
        seller = self._signed_move(token_id, to, nonce, public_key, signature, message)
        return {
            "token_id": token_id,
            "seller": seller,
            "buyer": to,
            "price_eth": price_eth,
            "seller_receives": price_eth - royalty,
            "creator": creator,
            "creator_royalty": royalty,
        }

    def _signed_move(
        self,
        token_id: int,
        to: str,
        nonce: int,
        public_key: str,
        signature: str,
        message: bytes,
    ) -> str:
        """Ask the gate, move the token, use up the nonce. Returns the old owner."""
        owner = self.owner_of(token_id)
        self.gate.check(owner, public_key, message, signature, nonce)
        NFTCollection.transfer(self, token_id, caller=owner, to=to)  # proven owner
        self.gate.consume(owner)
        return owner


class SignedLedger(TokenLedger):
    """Notebook 8's token ledger, keyed by address. Money moves only by signature."""

    def __init__(
        self, symbol: str, blockchain: Blockchain, network: Network, gate: NonceGate
    ) -> None:
        """The same ledger and receipts, plus a gate."""
        super().__init__(symbol, blockchain, network)
        self.gate = gate

    def transfer_message(self, to: str, amount: float, nonce: int) -> bytes:
        """The exact bytes a holder signs to send ``amount`` to ``to``."""
        return self.gate.payload(
            "token.transfer", symbol=self.symbol, to=to, amount=amount, nonce=nonce
        )

    @override
    def transfer(  # type: ignore[override]  # `sender` is gone: the key decides
        self, to: str, amount: float, nonce: int, public_key: str, signature: str
    ) -> bool:
        """Pay from the signer's own address, if they signed this exact payment."""
        sender = address_of(public_key)  # nobody names the sender any more
        message = self.transfer_message(to, amount, nonce)
        try:
            self.gate.check(sender, public_key, message, signature, nonce)
        except PermissionError as error:  # failures get a receipt too (notebook 7)
            self._record(
                {
                    "event": "REJECTED",
                    "symbol": self.symbol,
                    "from": sender,
                    "reason": type(error).__name__,
                }
            )
            raise
        moved = super().transfer(sender, to, amount)
        if moved:
            self.gate.consume(sender)
        return moved
