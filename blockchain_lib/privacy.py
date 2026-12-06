"""Following the money, and two mixers that try to stop it. Taught in notebook 15.

Every function here only reads blocks that every node already has:

- ``public_transfers``  -- every TRANSFER receipt on the chain
- ``follow_the_money``  -- walk outgoing payments from one known address
- ``blocks_mentioning`` -- which blocks contain this exact text?

And two attempts to break the trail:

- ``OperatorMixer`` -- a person pools deposits and pays them out. Trust moves.
- ``NaiveMixer``    -- notebook 3's Merkle tree instead of a person. Secure,
  not private.

Notebook 15 defines these inline so the lesson reads in one place. Later
notebooks import this copy.

TEACHING CODE. Not audited, not for anybody's money.
"""

from __future__ import annotations

import json
from collections import deque

from blockchain_lib.accounts import AccountLedger
from blockchain_lib.contracts import SmartContract
from blockchain_lib.keys import Wallet
from blockchain_lib.merkle import MerkleTree, sha256, verify_proof
from blockchain_lib.signed import SignedLedger
from blockchain_lib.stablecoin import Blockchain


def public_transfers(chain: Blockchain) -> list[dict[str, object]]:
    """Every TRANSFER receipt on the chain, with the block it landed in."""
    transfers = []
    for block in chain.chain:
        try:
            record = json.loads(block.data)
        except (json.JSONDecodeError, TypeError):
            continue  # a contract call or a tick, not a receipt
        if isinstance(record, dict) and record.get("event") == "TRANSFER":
            transfers.append({**record, "block": block.index})
    return transfers


def follow_the_money(chain: Blockchain, start: str) -> dict[str, list[str]]:
    """Walk every outgoing payment from ``start``, breadth first.

    Returns each address reached, with the path of addresses that reached it.
    """
    edges: dict[str, list[str]] = {}
    for t in public_transfers(chain):
        edges.setdefault(str(t["from"]), []).append(str(t["to"]))
    paths = {start: [start]}
    queue = deque([start])
    while queue:
        here = queue.popleft()
        for there in edges.get(here, []):
            if there not in paths:
                paths[there] = paths[here] + [there]
                queue.append(there)
    return paths


def blocks_mentioning(chain: Blockchain, text: str) -> list[int]:
    """Which blocks contain this exact text? A label is a label."""
    return [block.index for block in chain.chain if text in block.data]


class OperatorMixer:
    """A mixer run by a person. Pays everyone out of one wallet. Keeps a notebook."""

    def __init__(
        self, wallet: Wallet, ledger: SignedLedger, denomination: float
    ) -> None:
        """The operator's own key, the ledger, and the one deposit size allowed."""
        self.wallet = wallet
        self.ledger = ledger
        self.denomination = denomination
        self._links: dict[str, str] = {}  # depositor -> payout address. The secret.

    def deposit(self, request: dict[str, object], payout_to: str) -> bool:
        """Take a signed payment to the operator, and privately note the payout."""
        if (
            request["to"] != self.wallet.address
            or request["amount"] != self.denomination
        ):
            raise ValueError("Pay exactly one denomination to the operator.")
        if not self.ledger.transfer(**request):  # type: ignore[arg-type]
            return False
        self._links[str(request["public_key"])] = payout_to
        return True

    def pay_out(self) -> None:
        """Later, in an order unrelated to the deposits, pay every payout address."""
        for payout_to in sorted(self._links.values()):  # sorted: not deposit order
            nonce = self.ledger.gate.nonce_of(self.wallet.address)
            message = self.ledger.transfer_message(payout_to, self.denomination, nonce)
            self.ledger.transfer(
                to=payout_to,
                amount=self.denomination,
                nonce=nonce,
                public_key=self.wallet.public_key,
                signature=self.wallet.sign(message),
            )

    def subpoena(self) -> dict[str, str]:
        """What the operator hands over to a court, a hacker, or a bribe."""
        return dict(self._links)


class InvalidProofError(PermissionError):
    """The withdrawal proof did not check out."""


class AlreadySpentError(PermissionError):
    """This deposit has already been withdrawn."""


class NaiveMixer(SmartContract):
    """Equal deposits into notebook 3's Merkle tree. No operator, no link table."""

    def __init__(
        self, address: str, ledger: AccountLedger, denomination: float
    ) -> None:
        """Every deposit is the same size, so amounts cannot link anyone."""
        super().__init__(address)
        self.ledger = ledger
        ledger.register(self)  # deploy: notebook 14's address-to-code record
        self.denomination = denomination
        self.leaves: list[str] = []
        self.spent: set[str] = set()

    @property
    def root(self) -> str:
        """The Merkle root over every commitment deposited so far."""
        return MerkleTree(self.leaves).root

    def deposit(
        self, commitment: str, nonce: int, public_key: str, signature: str
    ) -> int:
        """Pull one denomination from the signer (notebook 12), and add a leaf."""
        paid = self.ledger.transfer(
            to=self.address,
            amount=self.denomination,
            nonce=nonce,
            public_key=public_key,
            signature=signature,
        )
        if not paid:
            raise ValueError("Depositor cannot cover the denomination.")
        self.leaves.append(commitment)
        return len(self.leaves) - 1

    def withdraw(
        self, recipient: str, secret: str, merkle_proof: list[tuple[str, str]]
    ) -> bool:
        """Reveal the secret behind a leaf and prove the leaf is in the tree."""
        commitment = sha256(secret)  # only the depositor knows what hashes to it
        if commitment in self.spent:
            raise AlreadySpentError("This deposit was already withdrawn.")
        if not verify_proof(sha256(commitment), merkle_proof, self.root):
            raise InvalidProofError("Merkle proof does not reach the root.")
        self.spent.add(commitment)
        return self.ledger.contract_transfer(self, recipient, self.denomination)
