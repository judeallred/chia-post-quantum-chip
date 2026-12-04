CHIP Number   | 
:-------------|:----
Title         | Post-quantum custody with SHRINCS
Description   | Puzzles and a key derivation that let wallets hold coins under hash-based SHRINCS keys, with no consensus change.
Author        | [Jude Allred](https://github.com/judeallred)
Editor        | 
Comments-URI  | 
Status        | 
Category      | Standards Track
Sub-Category  | Primitive
Created       | 2026-12-02
Requires      | [0043](https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0043.md) (only for the vault members)
Replaces      | 
Superseded-By | 

## Abstract

This CHIP defines a standard way to hold coins on Chia under a key that a quantum computer can't forge. It specifies a puzzle, `p2_shrincs`, that takes the place of the standard puzzle as the inner puzzle of a wallet's coins, CATs, NFTs and DIDs, and that authorizes a spend with a [SHRINCS](https://github.com/SHRINCS/shrincs-bip) signature, which is built from SHA-256 alone. It also specifies a hybrid puzzle that needs a BLS signature as well, member puzzles that make a vault post-quantum, the two inner puzzles of a plot NFT with a SHRINCS owner key, the message that a key signs, and how keys are derived from a mnemonic. Everything runs under today's consensus rules: no fork is needed.

The CHIP protects custody, which includes vaults and who owns a plot NFT. Farming keys and the VDF need a hard fork, and they're the subject of the companion CHIP, [Post-quantum consensus](chip-post-quantum-consensus.md).

## Motivation

Every key that authorizes a spend on Chia today is a BLS12-381 key, or in vaults a secp256k1 or secp256r1 key. Shor's algorithm breaks all three. A coin's public key is revealed when a coin of the same address is spent, and addresses are widely reused, so an attacker with a large enough quantum computer could take most coins without waiting for their owners to spend them.

Chia can fix this for custody without a fork. A coin is locked by a program, and a program can verify any signature scheme that the CLVM can compute. Hash-based signatures need only SHA-256, which the CLVM has had from the start. [chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs) showed that a SHRINCS verifier fits in a spend with room to spare.

What's missing is agreement. A verifier isn't a spendable coin, and wallets that each wrap it differently can't restore each other's keys, find each other's coins, or take each other's offers. This CHIP is that agreement:

* **Wallets** get one inner puzzle and one derivation, so a mnemonic restores the same addresses in every wallet.
* **Users** can move funds to quantum-safe addresses now, long before they're needed, and at their own pace.
* **Vaults, CATs, NFTs, DIDs, offers and clawbacks** keep working, because they wrap an inner puzzle and don't look at how it authorizes a spend.

The reference implementation shows that it's feasible: the puzzles are a few hundred lines of Rue, and they spend coins through the mempool of a simulated blockchain under the unchanged CAT, singleton, vault and clawback puzzles.

## Backwards Compatibility

This CHIP adds puzzles and changes nothing that exists.

* **No consensus change.** The puzzles use operators that have been on mainnet since launch, and are compiled for the operand limits that mainnet enforces until hard fork 2.
* **Existing coins aren't protected** until their owner sends them to a new address. Coins under the standard puzzle are exactly as exposed as before.
* **Addresses are ordinary addresses.** A `p2_shrincs` puzzle hash is a puzzle hash, so any wallet, exchange or puzzle can pay to one today without knowing about this CHIP.
* **Old wallets don't see the new coins.** A wallet that doesn't implement this CHIP doesn't derive the keys, so it doesn't show coins held under them.
* **The standard puzzle's hidden puzzle isn't carried over.** See the rationale.
* **Pools have to recognize the new plot NFT puzzles.** The pool protocol checks that a plot NFT's inner puzzle is one of the two it knows. A pool that hasn't been updated will reject a plot NFT that uses the puzzles of this CHIP.

## Rationale

### Why SHRINCS

A signature scheme for coins has to rest on assumptions that will hold for decades, be cheap to verify in the CLVM, and have small signatures, since every byte of a spend costs 12,000.

* **Hash-based schemes** rest only on the hash function, which is the most conservative assumption available, and the CLVM already has SHA-256.
* **Lattice schemes** (ML-DSA, FN-DSA) rest on newer assumptions, and the CLVM has no operators for them, so they would need a fork.
* **Stateless hash-based schemes** (SLH-DSA) have signatures of 7,856 bytes or more.
* **Stateful hash-based schemes** (XMSS, LMS) have small signatures, but a wallet that loses track of its state and signs twice with one counter can lose its key.

SHRINCS puts a stateful tree and a stateless tree under one 48 byte public key. A wallet signs with the stateful tree (548 bytes for the first signature) while it's sure of its counter, and falls back to the stateless tree (5,777 bytes) when it isn't, such as after it's restored from its mnemonic. This CHIP is pinned to [revision a5891ec5](https://github.com/SHRINCS/shrincs-bip/blob/a5891ec5b360a732c097e1d6af1ae59515a2560a/SHRINCS.md) of the SHRINCS BIP draft.

### Why the verifier is part of each puzzle

The puzzles could have taken the hash of a verifier and had the solution reveal it. Instead each puzzle includes the verifier, so that a puzzle is one program with one hash, and what's audited is what runs. The cost is the same either way: the verifier's bytes are in the spend. A block compresses repeated subtrees with back references, so the spends of a block share one copy.

### Why the verifier was ported to Rue

The verifier is a port of `verify.clsp` from chialisp-shrincs, function by function, so the two can be reviewed side by side. The port is 3,821 bytes rather than 4,704, and costs about 15% less to run. The tests run both on the same vectors and the same mutations.

### Why there's no hidden puzzle

The standard puzzle has a second path: a hidden puzzle, which is committed to in the synthetic public key. Revealing it means revealing the original BLS public key, and a quantum computer can find a secret key for any BLS public key. That path can't be kept. What wallets use it for is covered elsewhere: clawbacks have their own puzzle, and recovery belongs in a vault.

### Why a hybrid puzzle

SHRINCS is a draft and its verifier is new code. BLS is neither, but a quantum computer breaks it. `p2_hybrid` needs both signatures, so forging a spend takes breaking both: it's safe if either scheme holds. It costs 4% more than `p2_shrincs`. This CHIP recommends it as the default for wallets until the SHRINCS specification is final and the verifier has been audited.

### Why the message is signed in the puzzle

A BLS signature is checked by consensus, through an `AGG_SIG_ME` condition that adds the coin's id and the network's genesis challenge to the message. A SHRINCS signature is checked by the puzzle, so the puzzle has to bind it itself. The message commits to the coin's id, and the puzzle asserts that id with `ASSERT_MY_COIN_ID`. It also commits to the genesis challenge, which is curried in, and to a domain that separates the puzzles of this CHIP from each other.

### Why one tree shape

SHRINCS lets a key choose the shape and depth of its stateful tree, and the same seed gives a different public key for each choice. Wallets have to agree on one to restore each other's keys. This CHIP fixes it to the unbalanced tree of depth 255: key generation is fast (a fraction of a second in the unoptimized reference implementation), the first signatures are the smallest, and an address that's used a few times, as most are, pays the least.

### What didn't need a puzzle

* **Clawbacks.** The clawback puzzle takes the puzzle hashes of the sender and of the recipient, and never sees a key. It works with `p2_shrincs` wallets as it is, which the tests show.
* **DAOs.** The DAO puzzles don't verify signatures. Voting and proposals are authorized by the inner puzzle of the DAO CATs, which can be `p2_shrincs`.
* **CATs, NFTs, DIDs and offers.** They wrap the inner puzzle. The tests cover a CAT; NFTs, DIDs and offers are expected to work for the same reason, but aren't tested here yet.

## Specification

The puzzles are written in [Rue](https://rue-lang.com) 0.13.1 and are in [`puzzles`](../puzzles), next to their compiled hex and tree hashes. A puzzle is identified by its tree hash, and another compiler version can produce different bytecode, so the hashes below are the standard, not the source.

| Puzzle | Bytes | Tree hash |
| --- | ---: | --- |
| `p2_shrincs` | 3,957 | `e3a07dbc564a9febc41f3a50191ffd7f78f4705c6b4c19b15e09bf0dad853548` |
| `p2_hybrid` | 4,002 | `ea1106df57fbdefd5af33f7e09fd7e09268bd2f4484e18c556979385d78b398b` |
| `shrincs_member` | 3,870 | `7cce0b4644c8e01f6a2b6cd2784508b916d6dd3f0d2cbec2d1c94c19e34af693` |
| `shrincs_member_puzzle_assert` | 3,877 | `11c5c716cd0c617ecf5510df21376f2b25de5ad4f9c24bd1dec4ca49709663d7` |
| `shrincs_m_of_n_member` | 4,025 | `61e8a753658ef8c37c8d35fa9ef31a42f3f70a7094c1f99062c3c66db32aeec3` |
| `pq_pool_member_innerpuz` | 4,170 | `8718158ccc31b0b4884180de39a19c74204613eaa709d24bee24b48f19034007` |
| `pq_pool_waitingroom_innerpuz` | 4,225 | `b576ce4c883ba31fc15ced3bfca35de7f7f0504bf5daae9c32a511076e262613` |
| `shrincs_verify` (the verifier alone, for testing) | 3,821 | `965d74f7f44e538dfe28ccd60a94b83b083dece9cdc359672243d792a0c2f9c4` |

These hashes will change before this CHIP is final, whenever the puzzles or the pinned SHRINCS revision change.

### Keys and signatures

A public key is 48 bytes: `pk_seed || sl_root || sf_root`, each 16 bytes. A signature is one atom in the wire format of the SHRINCS draft: 548 to 4,619 bytes on the stateful path, and 5,777 bytes on the stateless path. A signature is made over a 32 byte message with an empty context.

### The signed message

Every puzzle of this CHIP verifies a signature of

```
message = sha256(domain || payload || coin_id || genesis_challenge)
```

| Field | Size | Value |
| --- | ---: | --- |
| `domain` | varies | An ASCII string that names the puzzle, from the table below |
| `payload` | 32 | What's being authorized, usually the tree hash of a delegated puzzle |
| `coin_id` | 32 | The id of the coin being spent |
| `genesis_challenge` | 32 | The additional data of `AGG_SIG_ME` on the network, which is the genesis challenge |

| Puzzle | Domain | Payload |
| --- | --- | --- |
| `p2_shrincs`, `p2_hybrid` | `CHIP-PQ1:p2` | The tree hash of the delegated puzzle |
| `shrincs_member`, `shrincs_m_of_n_member` | `CHIP-PQ1:member` | The tree hash of the delegated puzzle, which the vault passes in |
| `shrincs_member_puzzle_assert` | `CHIP-PQ1:member-puzzle` | The same, and the message has the coin's puzzle hash where the others have its id |
| `pq_pool_member_innerpuz` | `CHIP-PQ1:pool-member` | The tree hash of the extra data |
| `pq_pool_waitingroom_innerpuz` | `CHIP-PQ1:pool-waiting-room` | The tree hash of `(new_puzzle_hash extra_data)` |

The fields after the domain have fixed sizes, so two domains of different lengths can't give the same message.

### `p2_shrincs`

Curried arguments: `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Solution: `(my_coin_id signature delegated_puzzle delegated_solution)`.

The puzzle verifies `signature` with `PUBLIC_KEY` over the message whose payload is the tree hash of `delegated_puzzle` and whose coin is `my_coin_id`, and raises if it isn't valid. It returns `(ASSERT_MY_COIN_ID my_coin_id)` followed by the conditions of running `delegated_puzzle` with `delegated_solution`.

As with the standard puzzle, only the delegated puzzle is signed, and not its solution. Wallets are expected to sign a quoted list of conditions, `(q . conditions)`, and pass a nil solution.

### `p2_hybrid`

Curried arguments: `GENESIS_CHALLENGE`, `BLS_PUBLIC_KEY`, `SHRINCS_PUBLIC_KEY`.

Solution: the same as `p2_shrincs`.

It's `p2_shrincs` with one more condition after the first: `(AGG_SIG_ME BLS_PUBLIC_KEY delegated_puzzle_hash)`. The SHRINCS message is the same as for `p2_shrincs`.

### `shrincs_member`

A member puzzle for the vaults of CHIP-0043, with the interface of `secp256r1_member`.

Curried arguments: `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Arguments from the vault and the solution: `(delegated_puzzle_hash my_coin_id signature)`.

It verifies the signature and returns `((ASSERT_MY_COIN_ID my_coin_id))`.

### `shrincs_member_puzzle_assert`

`shrincs_member` for a signature that's made before the coin exists, like the other `_puzzle_assert` members of CHIP-0043.

Curried arguments: `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Arguments from the vault and the solution: `(delegated_puzzle_hash my_puzzle_hash signature)`.

The message has `my_puzzle_hash` in the place of the coin's id, and the puzzle returns `((ASSERT_MY_PUZZLEHASH my_puzzle_hash))`. The signature authorizes the delegated puzzle for every coin with that puzzle hash. A vault keeps its puzzle hash from spend to spend, so the delegated puzzle has to prevent the replay itself.

### `shrincs_m_of_n_member`

M of N SHRINCS keys in one member puzzle.

Curried arguments: `GENESIS_CHALLENGE`, `M`, `PUBLIC_KEYS` (a list).

Arguments from the vault and the solution: `(delegated_puzzle_hash my_coin_id signatures)`.

`signatures` has one item for each key, in the order of `PUBLIC_KEYS`: a signature, or nil for a key that doesn't sign. Each key signs the message of `shrincs_member`. The puzzle raises if a signature that's given doesn't verify, or if fewer than `M` are given, and returns `((ASSERT_MY_COIN_ID my_coin_id))`.

A vault SHOULD use this in place of `shrincs_member` puzzles under the m of n puzzle of CHIP-0043. That puzzle reveals every member that signs, and so one copy of the verifier for each. A 2 of 3 spend costs about a quarter as much with this member (see [Costs](#costs)). What it gives up is that the keys that don't sign stay hidden.

### Post-quantum vaults

CHIP-0043 is the standard for vaults. The vault that wallets use is a singleton whose inner puzzle is a CHIP-0043 puzzle; coins that it holds have a `singleton_member` puzzle and are spent by a message from the singleton; and a recovery key is a member under restrictions, which let it move the vault only to a 1 of 2 of the same custody and a new key that has to wait.

Of those parts, only the members that verify a signature depend on a key: BLS, secp256k1, secp256r1, passkey and EIP-712 members, all of which a quantum computer forges. The singleton, the m of n puzzles, `singleton_member`, the message, and the restrictions (`enforce_dpuz_wrappers`, `force_1_of_2_w_restricted_variable`, `timelock`, `prevent_condition_opcode`, `prevent_multiple_create_coins`) contain no key and need no change.

A vault is post-quantum when every path that can spend it ends in members of this CHIP. One other member on any path that can spend alone, or that can meet a threshold with other such members, leaves the vault only as safe as that member. That includes the recovery key.

A vault of today becomes post-quantum by a spend that recreates it with new custody, which its current keys sign. Its launcher id stays the same, and so do the puzzle hashes of the coins that it holds.

Vaults also remove the main operational risk of this CHIP for the keys that matter most. A member key belongs to one device, which is what makes a stateful counter trustworthy.

### `pq_pool_member_innerpuz` and `pq_pool_waitingroom_innerpuz`

These are `pool_member_innerpuz` and `pool_waitingroom_innerpuz` with two changes: `GENESIS_CHALLENGE` is curried in first, and the owner's BLS public key is a SHRINCS public key, whose signature is one more argument at the end of the solution. They run under the unchanged singleton top layer (version 1.0, which passes truths), launcher and `p2_singleton_or_delayed_puzhash`.

| Puzzle | Curried arguments | Solution |
| --- | --- | --- |
| Member | `GENESIS_CHALLENGE POOL_PUZZLE_HASH P2_SINGLETON_PUZZLE_HASH OWNER_PUBLIC_KEY POOL_REWARD_PREFIX WAITING_ROOM_PUZZLE_HASH` | `(truths p1 pool_reward_height signature)` |
| Waiting room | `GENESIS_CHALLENGE POOL_PUZZLE_HASH P2_SINGLETON_PUZZLE_HASH OWNER_PUBLIC_KEY POOL_REWARD_PREFIX RELATIVE_LOCK_HEIGHT` | `(truths spend_type p1 p2 signature)` |

Absorbing a pool reward is unchanged, and takes no signature. Leaving takes the owner's signature, where the coin of the message is the singleton's id from the truths, which the singleton asserts. The `AGG_SIG_ME` condition of the original puzzles is gone from the output; the other conditions are the same.

### Key derivation

Hash-based keys have no unhardened derivation: a public key can't be derived from another public key. So every address has its own seed, derived from the wallet's master seed, and a wallet can't be watched from a single public key.

```
master_seed  = the 64 byte BIP-39 seed of the mnemonic, with an empty passphrase
shrincs_seed = HMAC-SHA512(key = "CHIP-PQ1 SHRINCS seed",
                           data = master_seed || be32(account) || be32(index))[0:48]
```

`shrincs_seed` is the 48 byte seed of SHRINCS key generation (`sk_seed || sk_prf || pk_seed`). The stateful tree of every key is unbalanced with a depth of 255, which is the tree configuration `0x00ff`. Account 0 is the wallet's default account.

For `p2_hybrid`, the BLS key of an index is the wallet's existing unhardened key of that index (`m/12381/8444/2/index`).

Test vectors, for the mnemonic of 23 times `abandon` followed by `art`, account 0, on mainnet:

| Index | SHRINCS seed | Public key | `p2_shrincs` address |
| ---: | --- | --- | --- |
| 0 | `7ea99cc3dd57fc558cadba402d643974f75b43ea36ed0f59fd0363ff46436b0d3665fe23dc738c5701b8846988cd513f` | `3665fe23dc738c5701b8846988cd513f43dc259eccf38e1d95372ae9c8222f9c9dd033ce25bc7ea3b5d111190532d54d` | `xch1nd8qm6g0ces9lwawdc6ffpsu0fmrrkdgldq70muam0ggdgxjyj9qzdxmuh` |
| 1 | `db514156fbdc10ff7c766b746131eb26aff0da5c7e9187b23319aab68e2dc674097d76f39a28a66dc88780c65687a5f5` | `097d76f39a28a66dc88780c65687a5f5df55fba3916ae653d77c6383e835c25b3daff9d091bb3d356067d4ed1ea2333a` | `xch1v7f8mvnlnml7jk9la6txc69acjkyamyd6v63djvznkmgeq5r6rjstwf4as` |

### Signing rules for wallets

A stateful signature is safe only if its counter is never used for another message. A wallet MUST:

1. Write the next counter of a key to durable storage before it releases a signature that uses the current one. A crash can waste a counter; it must never reuse one.
2. Sign on the stateless path whenever it can't be sure of a key's counter. That includes after a restore from the mnemonic, after a restore from a backup, and when another device may have signed with the same key.
3. Never infer a counter from the blockchain. A signature can be made and never confirmed.

A wallet SHOULD use a new address for change, as wallets do today. A key that signs only a few times never needs a large stateful signature, and its 256 stateful signatures never run out.

A wallet that replaces a transaction, such as to raise its fee, signs a new message and uses a new counter.

### Costs

Measured by [`poc/costs.py`](../poc/costs.py) for a spend that creates one coin. The total is the cost of running the puzzle, 12,000 for each byte of the puzzle and of the solution, and the cost of the conditions. A block has a cost of 11 billion.

| Spend | Puzzle bytes | Solution bytes | Execution cost | Total cost | Share of a block | Spends in a block |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard puzzle today (BLS) | 291 | 52 | 18,096 | 7,134,096 | 0.06% | 1,541 |
| `p2_shrincs`, stateful, counter 0 | 4,061 | 635 | 3,702,069 | 61,854,069 | 0.56% | 177 |
| `p2_shrincs`, stateful, counter 255 | 4,061 | 4,706 | 8,210,635 | 115,214,635 | 1.05% | 95 |
| `p2_shrincs`, stateless | 4,061 | 5,864 | 24,417,542 | 145,317,542 | 1.32% | 75 |
| `p2_hybrid`, stateful, counter 0 | 4,162 | 635 | 3,702,834 | 64,266,834 | 0.58% | 171 |
| `p2_hybrid`, stateful, counter 255 | 4,162 | 4,706 | 8,211,400 | 117,627,400 | 1.07% | 93 |
| `p2_hybrid`, stateless | 4,162 | 5,864 | 24,418,307 | 147,730,307 | 1.34% | 74 |
| 2 of 3 vault, three `shrincs_member` under the m of n puzzle | 926 | 9,272 | 168,507,873 | 292,683,873 | 2.66% | 37 |
| 2 of 3 vault, one `shrincs_m_of_n_member` | 4,487 | 1,190 | 7,396,433 | 77,320,433 | 0.70% | 142 |

A first stateful spend costs about 9 times a standard spend, and a stateless one about 20 times. These count a full copy of the puzzle for every spend. In a block, back references let spends share the verifier's bytes, which are about 47 million of each total, so a block of these spends holds more than the last column says. That saving wasn't measured here.

## Test Cases

The tests are in [`tests`](../tests), and run with `pytest`. Those that spend coins do it on chia-blockchain's simulator, through the mempool and into a block.

| File | What it shows |
| --- | --- |
| `test_shrincs_verifier.py` | The Rue verifier and the Chialisp verifier agree on the 18 valid vectors of chialisp-shrincs, on its 2 rejected vectors, and on 20 mutations of each valid vector |
| `test_p2_shrincs.py` | Stateful and stateless spends; counters are never reused across restarts; a signature is rejected for another delegated puzzle, coin, network or key; signed conditions tie spends together; `p2_hybrid` needs both signatures |
| `test_vault.py` | A 2 of 3 of `shrincs_member` puzzles under the unchanged m of n puzzle |
| `test_pq_vault.py` | A vault as wallets use them, with SHRINCS keys only: a singleton launched with a 2 of 3 `shrincs_m_of_n_member` and a restricted recovery key; a coin of the vault spent by its message; one key, or a key that isn't a member, refused; the recovery key refused when it pays itself or sends a message; a recovery started, cancelled by the custody keys, started again and finished after the wait, and not before; `shrincs_member_puzzle_assert` |
| `test_pool.py` | A plot NFT launched from a `p2_shrincs` coin: it absorbs rewards, leaves for the waiting room, waits out the lock, and joins another pool, and can't do so without the owner's signature. A plot NFT of today, with a BLS owner key, moves to a SHRINCS owner key and keeps absorbing rewards at its unchanged puzzle hash |
| `test_composition.py` | A CAT issued, sent and spent with `p2_shrincs` inner puzzles; a clawback between two `p2_shrincs` wallets, clawed back and claimed |
| `test_keys.py` | The derivation vectors above |

## Reference Implementation

The reference implementation is this repository:

* [`puzzles`](../puzzles): the Rue sources, compiled hex and tree hashes. `shrincs.rue` is the verifier, `pq.rue` is the signed message, and each other file with a `main` is a puzzle.
* [`poc/pqchip`](../poc/pqchip): Python drivers for the proofs of concept, which include the key derivation and a signer that keeps its counters on disk.
* [`vendor`](../vendor): the Chialisp verifier and its vectors, and the reference signer of the SHRINCS draft, at pinned revisions.

The drivers aren't a wallet. The signer is the reference implementation of a draft, and nothing protects its secret keys.

## Security

### What this CHIP protects, and what it doesn't

It protects coins held under its puzzles from an attacker who can forge BLS, secp256k1 and secp256r1 signatures. It doesn't protect:

* **Consensus.** Plot and farmer keys are BLS, so the same attacker could sign a different foliage for a block that another farmer won. The VDF is a class group VDF, which a quantum computer also breaks. Those need a hard fork, and are covered by the [consensus CHIP](chip-post-quantum-consensus.md).
* **Coins under other puzzles**, including every coin that exists today.
* **Farming rewards before they're absorbed**, to the extent that winning a block depends on BLS keys. A plot NFT with a SHRINCS owner key protects who can move the plot NFT between pools, and nothing else.
* **Authentication to a pool**, which uses a BLS key outside the blockchain. The consensus CHIP says what the pool protocol needs.

### The verifier and the scheme are unaudited

SHRINCS is a draft, and neither it, the Chialisp verifier nor this port has had a cryptographic review. The port is tested against the Chialisp verifier on vectors from the reference implementation, which shows that the two agree, and not that either is right. A coin locked to a puzzle of this CHIP stays locked to the revision of SHRINCS it was compiled for. Nobody should hold real funds under these puzzles before an audit, and `p2_hybrid` exists so that wallets have a safe default in the meantime.

### Reusing a counter

A stateful signature uses a one-time key. Two signatures of different messages with one counter give an attacker enough to forge others. This is the main operational risk of the CHIP, and the signing rules above exist for it. The most likely way to break them is to use one mnemonic in two wallets. A wallet can't know that it's the only one, so wallets SHOULD treat stateful signing as something the user turns on for a device, and sign statelessly otherwise.

### Signatures aren't aggregated

A BLS spend bundle has one aggregate signature, and its spends can't be pulled apart. A SHRINCS signature is in the solution of its spend, and anyone who sees the bundle can include that spend without the others. A wallet that needs its spends to happen together MUST say so in the conditions it signs, with `ASSERT_CONCURRENT_SPEND` or announcements. Offers already do this.

For the same reason, a spend is public before it's confirmed, with its signature. That's safe: the signature authorizes one delegated puzzle for one coin, which is all that an observer can do with it.

### Replay

The message commits to the coin's id, and a coin is spent once, so a signature can't be used again. It commits to the genesis challenge, so a signature for a coin on one network can't be used on a fork or a testnet that shares the coin. The domain keeps a signature for one puzzle of this CHIP from being accepted by another, should a key be used in both.

### The solution of the delegated puzzle isn't signed

As with the standard puzzle, whoever includes the spend chooses the solution of the delegated puzzle. A delegated puzzle that reads its solution has to be safe for any solution.

### Key exposure

A SHRINCS public key is revealed when its first coin is spent, like a BLS key. Unlike a BLS key, knowing it isn't known to help a quantum attacker: forging a signature takes breaking SHA-256 as SHRINCS uses it, truncated to 128 bits. The SHRINCS draft states the security level that it claims, and this CHIP inherits it.

### Open questions

* Whether the default should be `p2_hybrid` or `p2_shrincs`, and for how long.
* Whether a wallet should ever sign statefully by default.
* Whether observer (watch-only) wallets need a standard way to export a list of public keys.
* How pools should recognize and accept the plot NFT puzzles.
* Whether the SHRINCS draft will change its parameters or wire format before it's final, which changes every hash in this CHIP.

## Additional Assets

* [SHRINCS BIP draft, revision a5891ec5](https://github.com/SHRINCS/shrincs-bip/blob/a5891ec5b360a732c097e1d6af1ae59515a2560a/SHRINCS.md)
* [chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs), the Chialisp verifier that the Rue verifier is ported from
* [chialisp-sphincs-minus](https://github.com/emlowe/chialisp-sphincs-minus), an experimental verifier for another hash-based scheme, which needs hard fork 2

## Copyright

Copyright and related rights waived via [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
