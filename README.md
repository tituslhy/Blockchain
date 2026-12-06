# Blockchain

Learn blockchain concepts by building small, deterministic models: each notebook makes one mechanism visible, then explains both what it does and what it cannot guarantee.

## Layout

- [`notebooks/`](notebooks/) — numbered lessons. New classes are defined **inline** in the notebook that first teaches them, then reused.
- [`blockchain_lib/`](blockchain_lib/) — the canonical copies of those classes. Every class in this package is used in the notebooks; we extract them as we go so later lessons can import the same objects instead of reinventing them.

Notebook 4 (permissioned chains) stays self-contained and does not land a module in `blockchain_lib/`.

## Notebooks

1. [Blockchain basics and mining](<notebooks/1. blockchain_basics_mining.ipynb>) — hash links, tamper evidence, and PoW.
2. [Proof of Stake](<notebooks/2. blockchain_pos.ipynb>) — validators, weighted selection, rewards, and slashing.
3. [Merkle trees](<notebooks/3. merkle_trees.ipynb>) — compact commitments and membership proofs.
4. [Permissioned chains](<notebooks/4. permissioned_chains.ipynb>) — membership, endorsement, ordering, and MVCC.
5. [Mempools](<notebooks/5. mempools.ipynb>) — local network views, gossip, delay-caused forks, and attestations.
6. [Oracles and smart contracts](<notebooks/6. oracles_and_smart_contracts.ipynb>) — contracts at addresses, calls in `Block`s, contract-to-contract reads, and oracle reports that change from block to block.
7. [Flash loans](<notebooks/7. flash_loans.ipynb>) — same contracts, first shoved with owned ETH, then a flash loan: atomic exploits, rollback, and included ≠ succeeded.
8. [Stablecoins](<notebooks/8. stablecoins.ipynb>) — fictional USD reserves, TitusCoin issuance, transfers, redemption, and depeg pressure.
9. [Cross-chain atomic settlement](<notebooks/9. cross_chain_atomic_settlement.ipynb>) — HTLC locks, secret revelation, asymmetric timelocks, and refunds across independent chains.
10. [NFTs](<notebooks/10. nfts.ipynb>) — individual token ownership, copyable files, royalty quotations and bypasses, provenance, and the perfectly valid pointer to a missing artifact.
11. [Keys and signatures](<notebooks/11. keys_and_signatures.ipynb>) — the typed-`caller` heist, why passwords fail on a public chain, secp256k1 keys, Schnorr signatures, the reused nonce that leaks a private key, a `SignedNFT` that finally asks for ID, and the replay attack it still allows.
12. [Nonces and chain IDs](<notebooks/12. nonces_and_chain_ids.ipynb>) — why a genuine signature can be replayed, account nonces, the 2016 chain split and EIP-155 chain IDs, a `GatedNFT` and `SignedLedger` with no typed name left anywhere, and the leaked or lost key that signatures cannot fix.
13. [Wallets and custody](<notebooks/13. wallets_and_custody.ipynb>) — a wallet as a keyring, seed phrases that survive a lost phone, Shamir's secret sharing, threshold signing where the key never exists, and the blind-signing attack (Bybit, 2025) that none of it stops.
14. [Account abstraction](<notebooks/14. account_abstraction.ipynb>) — contracts that pay with no key (`msg.sender`), a `SmartAccount` whose rule decides how many approvals a payment needs, guardian recovery with a timer and a veto, and how public all of it is.
15. [Privacy](<notebooks/15. privacy.ipynb>) — pseudonymous is not anonymous: fresh addresses, following the money, a mixer run by an operator who holds every link, and a Merkle-tree mixer that is secure but not private.
16. [Zero knowledge](<notebooks/16. zero_knowledge.ipynb>) — nullifiers, a small real zero-knowledge proof built from curve arithmetic, forging a transcript to see why it leaks nothing, a private mixer that survives three attacks, what a SNARK buys, and where notebooks 11–16 leave you.

## Where each library module is first instantiated

| Module | First instantiated in |
| --- | --- |
| [`pow.py`](blockchain_lib/pow.py) | [1. Blockchain basics and mining](<notebooks/1. blockchain_basics_mining.ipynb>) |
| [`pos.py`](blockchain_lib/pos.py) | [2. Proof of Stake](<notebooks/2. blockchain_pos.ipynb>) |
| [`merkle.py`](blockchain_lib/merkle.py) | [3. Merkle trees](<notebooks/3. merkle_trees.ipynb>) |
| [`mempool.py`](blockchain_lib/mempool.py) | [5. Mempools](<notebooks/5. mempools.ipynb>) |
| [`contracts.py`](blockchain_lib/contracts.py) | [6. Oracles and smart contracts](<notebooks/6. oracles_and_smart_contracts.ipynb>) |
| [`flash_loan.py`](blockchain_lib/flash_loan.py) | [7. Flash loans](<notebooks/7. flash_loans.ipynb>) |
| [`stablecoin.py`](blockchain_lib/stablecoin.py) | [8. Stablecoins](<notebooks/8. stablecoins.ipynb>) |
| [`htlc.py`](blockchain_lib/htlc.py) | [9. Cross-chain atomic settlement](<notebooks/9. cross_chain_atomic_settlement.ipynb>) |
| [`nft.py`](blockchain_lib/nft.py) | [10. NFTs](<notebooks/10. nfts.ipynb>) |
| [`keys.py`](blockchain_lib/keys.py) | [11. Keys and signatures](<notebooks/11. keys_and_signatures.ipynb>) |
| [`signed.py`](blockchain_lib/signed.py) | [12. Nonces and chain IDs](<notebooks/12. nonces_and_chain_ids.ipynb>) |
| [`custody.py`](blockchain_lib/custody.py) | [13. Wallets and custody](<notebooks/13. wallets_and_custody.ipynb>) |
| [`accounts.py`](blockchain_lib/accounts.py) | [14. Account abstraction](<notebooks/14. account_abstraction.ipynb>) |
| [`privacy.py`](blockchain_lib/privacy.py) | [15. Privacy](<notebooks/15. privacy.ipynb>) |
| [`mixer.py`](blockchain_lib/mixer.py) | [16. Zero knowledge](<notebooks/16. zero_knowledge.ipynb>) |
