"""Shared blockchain teaching primitives backing the course notebooks.

Each submodule is the canonical implementation backing one notebook's
narrative; the notebooks explain *why*, this package is just the *what*:

- ``blockchain_lib.pow``        -- notebook 1 (hash chaining + proof of work)
- ``blockchain_lib.pos``        -- notebook 2 Part 1 (proof of stake)
- ``blockchain_lib.merkle``     -- notebook 3 (Merkle trees)
- ``blockchain_lib.mempool``    -- notebook 5 (local mempools + gossip)
- ``blockchain_lib.contracts``  -- notebook 6 (smart contracts + oracles)
- ``blockchain_lib.flash_loan`` -- notebook 7 (atomic flash-loan execution)
- ``blockchain_lib.stablecoin`` -- notebooks 8 and 9 (fiat-backed tokens)
- ``blockchain_lib.htlc``       -- notebook 9 (hash-locked cross-chain escrow)
- ``blockchain_lib.nft``        -- notebook 10 (NFT ownership + royalty quotations)
- ``blockchain_lib.keys``       -- notebook 11 (secp256k1 keys, Schnorr signatures, SignedNFT)
- ``blockchain_lib.signed``     -- notebook 12 (nonces, chain IDs, GatedNFT, SignedLedger)
- ``blockchain_lib.custody``    -- notebook 13 (seed phrases, Shamir shares, threshold keys)
- ``blockchain_lib.accounts``   -- notebook 14 (contract senders, smart accounts, recovery)
- ``blockchain_lib.privacy``    -- notebook 15 (following the money, operator and Merkle mixers)
- ``blockchain_lib.mixer``      -- notebook 16 (nullifiers, zero-knowledge withdrawals)

Notebook 5 defines ``Transaction`` and ``Network`` inline. From notebook 6
onwards the same two imports appear at the top:

    from blockchain_lib.mempool import Network, Transaction
    from blockchain_lib.pos import Block, Blockchain, Validator

Notebook 7 then adds:

    from blockchain_lib.contracts import (
        AMMPool, LendingProtocol, Loan, MedianOracle, PriceFeed, PriceReport,
        submit_call,
    )
    from blockchain_lib.flash_loan import FlashLoanProvider, run_flash_attack

Notebooks 8 and 9 continue the same objects:

    from blockchain_lib.stablecoin import Blockchain, FiatBackedIssuer, TokenLedger
    from blockchain_lib.htlc import HTLCManager

Notebook 10 defines ``TokenMetadata`` and ``NFTCollection`` inline before
using them. Their reusable copies live in ``blockchain_lib.nft``.

Notebook 11 defines the curve maths, ``schnorr_sign``, ``verify``,
``Wallet`` and ``SignedNFT`` inline. Their reusable copies live in ``blockchain_lib.keys``.

Notebook 12 defines ``NonceGate``, ``ChainGate``, ``GatedNFT`` and
``SignedLedger`` inline. Their reusable copies live in ``blockchain_lib.signed``.

Notebook 13 defines ``HDWallet``, the Shamir functions, ``ThresholdKey`` and
``describe`` inline. Their reusable copies live in ``blockchain_lib.custody``.

Notebook 14 defines ``AccountLedger``, ``SmartAccount`` and ``RecoverableAccount``
inline. Their reusable copies live in ``blockchain_lib.accounts``.

Notebook 15 defines the chain-analysis functions, ``OperatorMixer`` and
``NaiveMixer`` inline. Their reusable copies live in ``blockchain_lib.privacy``.

Notebook 16 defines ``Note``, the proof functions and ``PrivateMixer``
inline. Their reusable copies live in ``blockchain_lib.mixer``.
"""
