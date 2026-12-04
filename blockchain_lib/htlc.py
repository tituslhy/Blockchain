"""HTLC escrow primitives taught in notebook 9.

Notebook 9 defines ``HTLCManager`` inline; this module keeps the reusable
copy. The hash helper is
``blockchain_lib.merkle.sha256`` — same digest as notebook 3.
"""

from __future__ import annotations

import json
from typing import Any

from blockchain_lib.merkle import sha256
from blockchain_lib.stablecoin import Blockchain, TokenLedger


class HTLCManager:
    """Manage hash-locked, time-limited escrows on one chain.

    Each lock is ``"locked"`` until it settles exactly once, either as
    ``"claimed"`` (before its deadline) or ``"refunded"`` (at or after it).
    """

    def __init__(self, blockchain: Blockchain, ledger: TokenLedger) -> None:
        """Bind this manager to one named chain and its token ledger.

        Args:
            blockchain: Chain whose height and name this escrow uses.
            ledger: Token ledger that debit/credits the locked amount.
        """
        self.blockchain = blockchain
        self.ledger = ledger
        self.locks: dict[str, dict[str, Any]] = {}

    def lock(
        self,
        sender: str,
        receiver: str,
        amount: float,
        hash_lock: str,
        timelock_height: int,
    ) -> bool:
        """Escrow funds behind a hash until they are claimed or expire.

        Args:
            sender: Holder whose tokens are debited now.
            receiver: Party who may claim by revealing the secret.
            amount: Tokens to lock. Must be positive.
            hash_lock: SHA-256 of the secret; safe to share.
            timelock_height: Deadline height. Claims must come before it;
                refunds are allowed from it onwards.

        Returns:
            True if the debit succeeded and the lock was recorded.
        """
        # One lock per hash on this chain; reusing one would overwrite escrow.
        if hash_lock in self.locks:
            return False
        if not self.ledger.lock_for_htlc(sender, amount, hash_lock):
            return False
        self.locks[hash_lock] = {
            "sender": sender,
            "receiver": receiver,
            "amount": amount,
            "timelock_height": timelock_height,
            "status": "locked",
        }
        return True

    def claim(self, hash_lock: str, secret: str, current_height: int) -> bool:
        """Reveal a matching secret and release the escrow to its receiver.

        Args:
            hash_lock: Hash that identifies the lock.
            secret: Preimage of ``hash_lock``. Published on-chain.
            current_height: Chain height used to test the deadline.

        Returns:
            True if the lock was open, the deadline had not passed, and the
            secret matched.
        """
        lock = self.locks.get(hash_lock)
        if lock is None or lock["status"] != "locked":
            return self._claim_failed("no open lock")
        if current_height >= lock["timelock_height"]:
            return self._claim_failed("deadline passed")
        if sha256(secret) != hash_lock:
            return self._claim_failed("wrong secret")
        # Close the lock first so it can never be claimed or refunded again.
        lock["status"] = "claimed"
        record = json.dumps(
            {
                "event": "HTLC_CLAIM",
                "receiver": lock["receiver"],
                "amount": lock["amount"],
                "hash_lock": hash_lock,
                "revealed_secret": secret,
            },
            sort_keys=True,
        )
        self.ledger.record_payload(record)
        print(
            f"  [{self.blockchain.name}] CLAIM: secret revealed on-chain = {secret!r}"
        )
        self.ledger.release_to(lock["receiver"], lock["amount"])
        return True

    def _claim_failed(self, reason: str) -> bool:
        """Print why a claim was refused and return ``False``."""
        print(f"  [{self.blockchain.name}] CLAIM FAILED: {reason}.")
        return False

    def refund(self, hash_lock: str, current_height: int) -> bool:
        """Return unclaimed escrow once its deadline height is reached.

        Args:
            hash_lock: Hash that identifies the lock.
            current_height: Chain height used to test the deadline.

        Returns:
            True if the lock was open and expired, and funds were returned.
        """
        lock = self.locks.get(hash_lock)
        if (
            lock is None
            or lock["status"] != "locked"
            or current_height < lock["timelock_height"]
        ):
            return False
        # Close the lock first so it can never be refunded or claimed again.
        lock["status"] = "refunded"
        record = json.dumps(
            {
                "event": "HTLC_REFUND",
                "sender": lock["sender"],
                "amount": lock["amount"],
            },
            sort_keys=True,
        )
        self.ledger.record_payload(record)
        self.ledger.refund_to(lock["sender"], lock["amount"])
        return True
