"""Account abstraction: the account is a rule, not a key. Taught in notebook 14.

Notebook 13 ended with a key that could only ever say "yes". This module
moves the rules into code the chain enforces:

- ``AccountLedger``      -- notebook 12's ``SignedLedger``, plus a second way
  to be the sender: be the contract that is running (Ethereum's ``msg.sender``)
- ``SmartAccount``       -- an account that is a contract: caps, approvals
- ``RecoverableAccount`` -- guardians can replace lost keys, slowly, and
  any current key can cancel

Notebook 14 defines these inline so the lesson reads in one place. Later
notebooks import this copy.

TEACHING CODE. Not audited, not for anybody's money.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import override

from blockchain_lib.contracts import SmartContract
from blockchain_lib.keys import verify
from blockchain_lib.signed import ChainGate, ReplayError, SignedLedger
from blockchain_lib.stablecoin import TokenLedger


class AccountLedger(SignedLedger):
    """Notebook 12's ledger. A key moves its own address; a contract moves its own."""

    def contract_transfer(
        self, contract: SmartContract, to: str, amount: float
    ) -> bool:
        """A contract pays from its OWN balance. It has no key: it IS the code running.

        Ethereum calls the payer ``msg.sender``, and the chain itself fills it
        in with whichever contract is executing. Nobody can sign as a contract,
        and nobody needs to.
        """
        return TokenLedger.transfer(self, contract.address, to, amount)

    @override
    def burn(self, contract: SmartContract, amount: float) -> bool:  # type: ignore[override]
        """Destroy tokens, but only a contract's own. Holders pay it first, signed."""
        if not isinstance(contract, SmartContract):
            raise PermissionError("Only a contract can burn, and only its own tokens.")
        return TokenLedger.burn(self, contract.address, amount)

    @override
    def lock_for_htlc(  # type: ignore[override]
        self, contract: SmartContract, amount: float, hash_lock: str
    ) -> bool:
        """Lock tokens for an HTLC, but only a contract's own. Same rule as ``burn``."""
        if not isinstance(contract, SmartContract):
            raise PermissionError("Only a contract can lock, and only its own tokens.")
        return TokenLedger.lock_for_htlc(self, contract.address, amount, hash_lock)


class NotEnoughApprovalsError(PermissionError):
    """Genuine signatures were presented, just not enough of them."""


class RecoveryError(PermissionError):
    """A recovery step came out of order, too early, or without enough guardians."""


class SmartAccount(SmartContract):
    """An account that is a contract. A signature is one input to a rule."""

    def __init__(
        self,
        address: str,
        ledger: AccountLedger,
        signers: list[str],
        small_cap: float,
        big_threshold: int,
    ) -> None:
        """Name the keys allowed to approve, and the rule for how many."""
        super().__init__(address)
        self.ledger = ledger
        self.gate = ChainGate(ledger.blockchain)  # notebook 12's nonce + chain ID
        self.signers = list(signers)  # public keys
        self.small_cap = small_cap
        self.big_threshold = big_threshold

    def spend_message(self, to: str, amount: float, nonce: int) -> bytes:
        """The exact bytes each approver signs."""
        return self.gate.payload(
            "account.spend", account=self.address, to=to, amount=amount, nonce=nonce
        )

    def approvals_needed(self, to: str, amount: float) -> int:
        """THE RULE. Override this one method and you have a different account."""
        return 1 if amount <= self.small_cap else self.big_threshold

    def count_valid(
        self, message: bytes, approvals: dict[str, str], keys: list[str]
    ) -> int:
        """How many DIFFERENT allowed keys genuinely signed ``message``."""
        return sum(
            1
            for pk, sig in approvals.items()
            if pk in keys and verify(pk, message, sig)
        )

    def execute(
        self, to: str, amount: float, nonce: int, approvals: dict[str, str]
    ) -> bool:
        """Pay from the account, if the rule is satisfied."""
        expected = self.gate.nonce_of(self.address)  # one counter for the account
        if nonce != expected:
            raise ReplayError(f"nonce {nonce} presented, expected {expected}.")
        message = self.spend_message(to, amount, nonce)
        got = self.count_valid(message, approvals, self.signers)
        need = self.approvals_needed(to, amount)
        if got < need:
            raise NotEnoughApprovalsError(
                f"{got} valid approval(s), need {need} for {amount:,.0f} TTC."
            )
        moved = self.ledger.contract_transfer(self, to, amount)
        if moved:
            self.gate.consume(self.address)
        return moved


@dataclass
class PendingRecovery:
    """A proposed change of keys, waiting for its timer."""

    new_signers: list[str]
    unlock_at: int


class RecoverableAccount(SmartAccount):
    """A ``SmartAccount`` whose keys guardians can replace: slowly, and cancellably."""

    def __init__(
        self,
        address: str,
        ledger: AccountLedger,
        signers: list[str],
        small_cap: float,
        big_threshold: int,
        guardians: list[str],
        guardian_quorum: int,
        delay_blocks: int,
    ) -> None:
        """Everything a ``SmartAccount`` has, plus guardians and a clock."""
        super().__init__(address, ledger, signers, small_cap, big_threshold)
        self.guardians = list(guardians)
        self.guardian_quorum = guardian_quorum
        self.delay_blocks = delay_blocks
        self.pending: PendingRecovery | None = None
        self.round = 0  # moves on after every outcome, so old votes die
        self.alerts: list[str] = []

    @property
    def height(self) -> int:
        """The clock is the chain: blocks, not seconds. Notebook 9's HTLCs too."""
        return len(self.ledger.blockchain.chain)

    def recovery_message(self, new_signers: list[str]) -> bytes:
        """What guardians sign to propose a new set of keys."""
        return self.gate.payload(
            "account.recover",
            account=self.address,
            new_signers=sorted(new_signers),
            round=self.round,
        )

    def cancel_message(self) -> bytes:
        """What any CURRENT key signs to kill a pending recovery."""
        return self.gate.payload(
            "account.cancel", account=self.address, round=self.round
        )

    def start_recovery(self, new_signers: list[str], approvals: dict[str, str]) -> int:
        """Guardians propose new keys. Nothing changes yet. A timer starts."""
        if self.pending is not None:
            raise RecoveryError("A recovery is already pending.")
        message = self.recovery_message(new_signers)
        got = self.count_valid(message, approvals, self.guardians)
        if got < self.guardian_quorum:
            raise RecoveryError(
                f"{got} guardian approval(s), need {self.guardian_quorum}."
            )
        unlock_at = self.height + self.delay_blocks
        self.pending = PendingRecovery(list(new_signers), unlock_at)
        self.alerts.append(
            f"ALERT to every current key: recovery started at block {self.height}, "
            f"takes effect at block {unlock_at}. Not you? Cancel."
        )
        return unlock_at

    def cancel_recovery(self, approvals: dict[str, str]) -> None:
        """ONE current key can veto. Phished guardians cannot outvote the owner."""
        if self.pending is None:
            raise RecoveryError("Nothing to cancel.")
        if self.count_valid(self.cancel_message(), approvals, self.signers) < 1:
            raise RecoveryError("Cancelling needs a signature from a current key.")
        self.pending = None
        self.round += 1
        self.alerts.append(
            f"ALERT to guardians: recovery cancelled at block {self.height}."
        )

    def finalise_recovery(self) -> None:
        """After the delay, anyone may call this. The new keys take over."""
        if self.pending is None:
            raise RecoveryError("No recovery pending.")
        if self.height < self.pending.unlock_at:
            raise RecoveryError(
                f"Too early: block {self.height}, unlocks at {self.pending.unlock_at}."
            )
        self.signers = self.pending.new_signers
        self.pending = None
        self.round += 1
        self.alerts.append(f"Recovery completed at block {self.height}. New keys rule.")
