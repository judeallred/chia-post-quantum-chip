CHIP Number   | 
:-------------|:----
Title         | Post-quantum custody with hash-based signatures
Description   | Puzzles, a verifier interface, two signature profiles and a key derivation that let wallets hold coins under hash-based keys, with no consensus change.
Author        | [Jude Allred](https://github.com/judeallred), [Earle Lowe](https://github.com/emlowe)
Editor        | 
Comments-URI  | 
Status        | 
Category      | Standards Track
Sub-Category  | Primitive
Created       | 2026-12-02
Requires      | [0036](https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0036.md) (only for the SPHINCS- profile), [0043](https://github.com/Chia-Network/chips/blob/main/CHIPs/chip-0043.md) (only for the vault members)
Replaces      | 
Superseded-By | 

## Abstract

This CHIP defines a standard way to hold coins on Chia under a key that a quantum computer can't forge. It specifies a puzzle, `p2_pq`, that takes the place of the standard puzzle as the inner puzzle of a wallet's coins, CATs, NFTs and DIDs, and that authorizes a spend with a hash-based signature. The signature scheme isn't part of the puzzle: a *verifier* program is curried into it, and a *profile* fixes the verifier, the key format and the key derivation of one scheme. This CHIP defines two profiles: [SHRINCS](https://github.com/SHRINCS/shrincs-bip), which is built from SHA-256 alone and has small stateful signatures, and [SPHINCS-](https://github.com/nconsigny/SPHINCS-), which is built from keccak256 and is stateless. It also specifies a hybrid puzzle that needs a BLS signature as well, a member puzzle for vaults, the two inner puzzles of a plot NFT with a hash-based owner key, the message that a key signs, and how keys are derived from a mnemonic. Everything runs under today's consensus rules: no fork is needed.

The CHIP protects custody, which includes vaults and who owns a plot NFT. Farming keys and the VDF need a hard fork, and they're the subject of the companion CHIP, [Post-quantum consensus](chip-post-quantum-consensus.md).

## Motivation

Every key that authorizes a spend on Chia today is a BLS12-381 key, or in vaults a secp256k1 or secp256r1 key. Shor's algorithm breaks all three. A coin's public key is revealed when a coin of the same address is spent, and addresses are widely reused, so an attacker with a large enough quantum computer could take most coins without waiting for their owners to spend them.

Chia can fix this for custody without a fork. A coin is locked by a program, and a program can verify any signature scheme that the CLVM can compute. Hash-based signatures need only a hash function: the CLVM has had SHA-256 from the start, and keccak256 runs inside the `softfork` guard since CHIP-0036. [chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs) and [chialisp-sphincs-minus](https://github.com/emlowe/chialisp-sphincs-minus) showed that verifiers for both schemes fit in a spend with room to spare.

What's missing is agreement. A verifier isn't a spendable coin, and wallets that each wrap it differently can't restore each other's keys, find each other's coins, or take each other's offers. This CHIP is that agreement:

* **Wallets** get one inner puzzle, one verifier interface and one derivation, so a mnemonic restores the same addresses in every wallet.
* **Users** can move funds to quantum-safe addresses now, long before they're needed, and at their own pace.
* **Vaults, CATs, NFTs, DIDs, offers and clawbacks** keep working, because they wrap an inner puzzle and don't look at how it authorizes a spend.
* **New schemes** need a verifier and a profile, and no new puzzles: the field is still moving, and a later CHIP can add a scheme that wallets, pools and indexers then recognize through puzzles they already know.

Other chains are at the same step. As of December 2026 these are drafts or plans, and none is active on mainnet:

* **Bitcoin.** BIP-360 (P2MR) adds an output type without Taproot's key path, and leaves the signature scheme to a later BIP; SHRINCS is a proposal for that scheme. BIP-361, a phased plan to stop spends by vulnerable outputs, is contested.
* **Ethereum.** User accounts can opt in through smart-contract accounts that check any scheme (EIP-8141, proposed for the 2027 Hegotá upgrade). SPHINCS- came out of that work, as a SPHINCS+ variant that's cheap to verify in a contract.

This CHIP is Chia's opt-in step, and takes both chains' leading hash-based candidates as its first two profiles. Like BIP-360, it doesn't decide whether or when to retire BLS.

The reference implementation shows that it's feasible: the puzzles are a few hundred bytes of Rue, and they spend coins through the mempool of a simulated blockchain under the unchanged CAT, singleton, vault and clawback puzzles, with either profile.

## Backwards Compatibility

This CHIP adds puzzles and changes nothing that exists.

* **No consensus change.** The puzzles and the SHRINCS verifier use operators that have been on mainnet since launch, and are compiled for the operand limits that mainnet enforces until hard fork 2. The SPHINCS- verifier uses keccak256 inside the `softfork` guard, as CHIP-0036 allows today.
* **Existing coins aren't protected** until their owner sends them to a new address. Coins under the standard puzzle are exactly as exposed as before.
* **Addresses are ordinary addresses.** A `p2_pq` puzzle hash is a puzzle hash, so any wallet, exchange or puzzle can pay to one today without knowing about this CHIP.
* **Old wallets don't see the new coins.** A wallet that doesn't implement this CHIP doesn't derive the keys, so it doesn't show coins held under them.
* **The standard puzzle's hidden puzzle isn't carried over.** See the rationale.
* **Spend bundles are standard.** A bundle that spends only `p2_pq` coins has the identity aggregate signature. Its signatures are in the solutions.
* **Signing APIs return BLS signatures.** The signer protocol (CHIP-0027 to CHIP-0031) and WalletConnect's spend signing return a signature to aggregate. These signatures go in the solution instead, so external signers and dApps need an extension of those APIs, which is out of scope.
* **Pools have to recognize the new plot NFT puzzles.** The pool protocol checks that a plot NFT's inner puzzle is one of the two it knows. A pool that hasn't been updated will reject a plot NFT that uses the puzzles of this CHIP.

## Rationale

### Why hash-based signatures

A signature scheme for coins has to rest on assumptions that will hold for decades, be cheap to verify in the CLVM, and have small signatures, since every byte of a spend costs 12,000.

* **Hash-based schemes** rest only on the hash function, which is the most conservative assumption available, and the CLVM can already compute them.
* **Lattice schemes** (ML-DSA, FN-DSA) rest on newer assumptions, and the CLVM has no operators for them, so they would need a fork. The verifier interface would fit them, if such an operator is ever added.
* **Stateless hash-based schemes** such as SLH-DSA have signatures of 7,856 bytes or more.
* **Stateful hash-based schemes** (XMSS, LMS) have small signatures, but a wallet that loses track of its state and signs twice with one counter can lose its key.

### Why two profiles

The two schemes make different trades, and neither is final.

* **SHRINCS** puts a stateful tree and a stateless tree under one 48 byte public key. A wallet signs with the stateful tree (548 bytes for the first signature) while it's sure of its counter, and falls back to the stateless tree (5,777 bytes) when it isn't, such as after it's restored from its mnemonic. It needs only SHA-256. This CHIP is pinned to [revision a5891ec5](https://github.com/SHRINCS/shrincs-bip/blob/a5891ec5b360a732c097e1d6af1ae59515a2560a/SHRINCS.md) of the SHRINCS BIP draft.
* **SPHINCS-** is stateless: every signature is 3,688 bytes, and there's no counter to lose. Its spends cost less than SHRINCS's stateless path, and less than SHRINCS's stateful path past about counter 214. It needs keccak256, and its signer is slower (about 3 seconds for a signature on one core). This CHIP is pinned to the C13 parameters of [upstream at 55b2f3e2](https://github.com/nconsigny/SPHINCS-/tree/55b2f3e25d8d7cc0df33ccdb13becca1a168b26f).

A wallet that can't keep state reliably, such as one restored often or shared between devices, can hold its coins under SPHINCS- and never face a counter. A wallet that can keep state gets SHRINCS's small signatures.

### Why the verifier is curried

Each puzzle of this CHIP takes the verifier of a profile as its first curried argument, and calls it as `(a VERIFIER (list PUBLIC_KEY MESSAGE SIGNATURE))`.

* **One puzzle per role, for every scheme.** There are five puzzles however many profiles there are. Wallets, indexers and pools learn each puzzle once, which matters most for pools, which have to be updated to accept a plot NFT puzzle. A new profile, or a fixed verifier, adds no puzzle.
* **Separate review.** The puzzles are 111 to 483 bytes and are reviewed once. A verifier is reviewed as a program of its own, and the bytes that are reviewed are the bytes that run, since a profile publishes its verifier and a puzzle curries it byte for byte.
* **Shared copies, by construction.** Under hard fork 2 a transaction pays for each distinct subtree of its spends once. The curried verifier is the same subtree in every puzzle of a profile, whatever compiled the puzzles, so a send pays for it once. A verifier compiled into each puzzle is shared too when the compiler happens to emit the same subtree, as Rue 0.13.1 does for this CHIP's first draft.
* **What it costs.** Currying adds 88 bytes and about 1,600 of execution to a spend, which is 1.7% more than a puzzle with the SHRINCS verifier compiled in (62.9 million against 61.9 million at counter 0). Under hard fork 2 both designs share the verifier equally well. The second SHRINCS coin of a send costs 17.8 million with `p2_pq`, and 17.7 million with the verifier compiled in. A `p2_hybrid` coin added to a `p2_pq` coin of the same profile costs 22.1 million, and 21.7 million with the verifiers compiled in.
* **What it gives up.** A puzzle hash no longer pins the scheme: anyone can curry a verifier that accepts every signature, and get an address that looks like any other `p2_pq` address. Wallets, pools and indexers MUST check a verifier's tree hash against the profiles they know (see [Security](#unknown-verifiers)).

### Why the SHRINCS verifier was ported to Rue

The SHRINCS verifier is a port of `verify.clsp` from chialisp-shrincs, function by function, so the two can be reviewed side by side. The port is 3,821 bytes rather than 4,704, and costs about 15% less to run. The tests run both on the same vectors and the same mutations.

### Why the SPHINCS- verifier runs in a guard

The SPHINCS- verifier is the Chialisp verifier of chialisp-sphincs-minus, unchanged, inside a `softfork` guard with extension 1, which is where today's rules allow keccak256. The guard has to declare the exact cost of what it runs before it runs it, and that cost varies a little from signature to signature, so the signature argument of this profile is a pair: `(cost . signature)`. A wallet finds the cost by running the verifier when it signs. The cost isn't signed: whoever changes it only makes the spend fail. From hard fork 2 the declared cost of this guard is ignored, and the same coins stay spendable with any cost.

Two alternatives were considered:

* **A verifier with keccak256 outside the guard.** It's smaller, but it can't run until hard fork 2, so coins sent to it can't move until then. The guarded verifier works before and after the fork, under one address.
* **Rue's `keccak256_verify`**, which wraps a single hash in a guard whose cost it computes from the input's length. It only checks a digest that the caller provides, and the SPHINCS- verifier computes about 335 hashes, each from the one before. The signature would have to carry each digest, which adds about 10.7 KB, or about 129 million in cost, to every spend.

### Why there's no hidden puzzle

The standard puzzle has a second path: a hidden puzzle, which is committed to in the synthetic public key. Revealing it means revealing the original BLS public key, and a quantum computer can find a secret key for any BLS public key. That path can't be kept. What wallets use it for is covered elsewhere: clawbacks have their own puzzle, and recovery belongs in a vault.

### Why a hybrid puzzle

The schemes are drafts and their verifiers are new code. BLS is neither, but a quantum computer breaks it. `p2_hybrid` needs both signatures, so forging a spend takes breaking both: it's safe if either holds. This isn't a BLS fallback, which a quantum attacker could take; it's a second lock. It costs 4% more than `p2_pq`. This CHIP recommends it as the default for wallets until the profiles are final and their verifiers have been audited.

### Why the message is signed in the puzzle

A BLS signature is checked by consensus, through an `AGG_SIG_ME` condition that adds the coin's id and the network's genesis challenge to the message. A hash-based signature is checked by the puzzle, so the puzzle has to bind it itself. The message commits to the coin's id, and the puzzle asserts that id with `ASSERT_MY_COIN_ID`. It also commits to the genesis challenge, which is curried in, and to a domain that separates the puzzles of this CHIP from each other.

### Why one key per address

Hash-based keys have no unhardened derivation, so every address has its own key, derived from the mnemonic. Change goes to a new address, as it does today. A SHRINCS key that signs a few times stays at its smallest signatures, and its 256 stateful signatures never run out. Payments to different addresses aren't linked by a shared key.

### Why one SHRINCS tree shape

SHRINCS lets a key choose the shape and depth of its stateful tree, and the same seed gives a different public key for each choice. Wallets have to agree on one to restore each other's keys. This CHIP fixes it to the unbalanced tree of depth 255: key generation is fast (a fraction of a second in the unoptimized reference implementation), the first signatures are the smallest, and an address that's used a few times, as most are, pays the least.

### Why SPHINCS- keys aren't upstream's

Upstream derives one SPHINCS- key from a mnemonic, for its Ethereum tooling. This CHIP derives a key for each address, as for SHRINCS, with a label of its own, so the same words don't give the same key as upstream's tooling. That also keeps a key's signatures on one chain, so a Chia key's signing limit isn't shared with another chain, and a signature made elsewhere can't be replayed here.

### What didn't need a puzzle

* **Clawbacks.** The clawback puzzle takes the puzzle hashes of the sender and of the recipient, and never sees a key. It works with `p2_pq` wallets as it is, which the tests show.
* **DAOs.** The DAO puzzles don't verify signatures. Voting and proposals are authorized by the inner puzzle of the DAO CATs, which can be `p2_pq`.
* **CATs, NFTs, DIDs and offers.** They wrap the inner puzzle. The tests cover a CAT; NFTs, DIDs and offers are expected to work for the same reason, but aren't tested here yet.

## Specification

The puzzles are written in [Rue](https://rue-lang.com) 0.13.1 and are in [`puzzles`](../puzzles), next to their compiled hex and tree hashes. The SPHINCS- verifier is written in Chialisp, compiled with chialisp 0.7.0, and is in [`verifiers/sphincs-minus`](../verifiers/sphincs-minus). A program is identified by its tree hash, and another compiler version can produce different bytecode, so the hashes below are the standard, not the source.

| Puzzle | Bytes | Tree hash |
| --- | ---: | --- |
| `p2_pq` | 217 | `3ec022aac3b62d3af0312c129de65bb151b685400b00be09022fb263b22f456f` |
| `p2_hybrid` | 256 | `e303fe687cd131c9e5b3eefe1c089c88910da60af491f46c3ccde5499c34fa66` |
| `pq_member` | 111 | `b7639114ae77b4b94ddb5ac50cf09ae6725186688ee035cde3a3dfb0e183177e` |
| `pq_member_puzzle_assert` | 114 | `8e07d4c9d5d74ba3d4d01627860d07a2ca76a8fde28c284316dfae27b9888635` |
| `pq_m_of_n_member` | 264 | `47d0fa83df44f004df991429134c9fe75dbd4ea93bb8cadd6516efc560af419f` |
| `pq_pool_member_innerpuz` | 428 | `52499ff3230dc207e587583b1a4dc1c5ee27ae09e461e537c788be409ff1412d` |
| `pq_pool_waitingroom_innerpuz` | 483 | `22de568f2b5869b5e44c625659c02e5c0c86bf7c520655de2ddb94b1014b60ce` |

| Profile | Verifier | Bytes | Tree hash |
| --- | --- | ---: | --- |
| SHRINCS | `shrincs_verify` | 3,821 | `965d74f7f44e538dfe28ccd60a94b83b083dece9cdc359672243d792a0c2f9c4` |
| SPHINCS- | `sphincs_minus_verify` | 3,641 | `54e3ce764559e08d9808ea473905679479140751005a9dc2d5175d6b21e33d6d` |

These hashes will change before this CHIP is final, whenever the puzzles, the verifiers or the pinned revisions of the schemes change.

### Verifiers

A verifier is a program that's run as `(a VERIFIER (list PUBLIC_KEY MESSAGE SIGNATURE))`, where `MESSAGE` is 32 bytes. A verifier:

* MUST return nil when the signature is valid, and MUST raise otherwise. The puzzles also refuse anything but nil.
* MUST depend only on its arguments, and MUST be deterministic.
* MUST NOT use elliptic curve or pairing operators. Its security rests on hash functions alone.
* MUST be curried byte for byte as its profile publishes it.

A profile is identified by its verifier's tree hash.

### Profiles

#### SHRINCS

* **Verifier:** `shrincs_verify`, the Rue port of chialisp-shrincs at revision a5891ec5 of the draft.
* **Public key:** 48 bytes: `pk_seed || sl_root || sf_root`, each 16 bytes.
* **Signature:** one atom in the wire format of the SHRINCS draft: 548 to 4,619 bytes on the stateful path, and 5,777 bytes on the stateless path. A signature is made over the 32 byte message with an empty context.
* **Key:** the first 48 bytes of the profile seed are the seed of SHRINCS key generation (`sk_seed || sk_prf || pk_seed`). The stateful tree of every key is unbalanced with a depth of 255, which is the tree configuration `0x00ff`, and has 256 one-time keys.
* **Label:** `CHIP-PQ1 SHRINCS seed`.
* **State:** stateful; see the signing rules.

#### SPHINCS-

* **Verifier:** `sphincs_minus_verify`: `verify.clsp` of [chialisp-sphincs-minus](https://github.com/emlowe/chialisp-sphincs-minus) at `29d8497d`, unchanged, run as `(softfork COST 1 VERIFY (list PUBLIC_KEY MESSAGE SIGNATURE))`.
* **Public key:** 32 bytes: the top 16 bytes of `PK.seed`, then the top 16 bytes of `PK.root`.
* **Signature:** the pair `(cost . signature)`, where `signature` is a C13 signature of 3,688 bytes, and `cost` is the cost of running `verify.clsp` on the public key, the message and the signature, plus 140. A wallet computes the cost when it signs. From hard fork 2, any cost is accepted.
* **Key:** with `s` the first 32 bytes of the profile seed, `PK.seed = mask_n(keccak256("pk_seed" || s))`, `SK.seed = keccak256("sk_seed" || s)`, and `PK.root` is the root of the top subtree, as upstream's `keygen::from_mnemonic` makes them from its own seed. Signing is deterministic.
* **Label:** `CHIP-PQ1 SPHINCS- seed`.
* **State:** stateless. Upstream gives about 2^22 signatures per key for these parameters, which no address comes near.

#### Adding a profile

A profile is added by a later CHIP, or a revision of this one, which MUST give: the verifier's source, compiled bytes and tree hash; the formats and sizes of keys and signatures; the label and how a key is made from the profile seed; whether it's stateful, and its signing limit; the hash functions it uses, and any fork that it depends on; measured costs; and test vectors.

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
| `p2_pq`, `p2_hybrid` | `CHIP-PQ1:p2` | The tree hash of the delegated puzzle |
| `pq_member`, `pq_m_of_n_member` | `CHIP-PQ1:member` | The tree hash of the delegated puzzle, which the vault passes in |
| `pq_member_puzzle_assert` | `CHIP-PQ1:member-puzzle` | The same, and the message has the coin's puzzle hash where the others have its id |
| `pq_pool_member_innerpuz` | `CHIP-PQ1:pool-member` | The tree hash of the extra data |
| `pq_pool_waitingroom_innerpuz` | `CHIP-PQ1:pool-waiting-room` | The tree hash of `(new_puzzle_hash extra_data)` |

The fields after the domain have fixed sizes, so two domains of different lengths can't give the same message. The message is the same for every profile: keys of different profiles are derived with different labels.

### `p2_pq`

Curried arguments: `VERIFIER`, `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Solution: `(my_coin_id signature delegated_puzzle delegated_solution)`.

The puzzle runs `VERIFIER` on `PUBLIC_KEY`, the message whose payload is the tree hash of `delegated_puzzle` and whose coin is `my_coin_id`, and `signature`, and raises if it raises or returns anything but nil. It returns `(ASSERT_MY_COIN_ID my_coin_id)` followed by the conditions of running `delegated_puzzle` with `delegated_solution`.

As with the standard puzzle, only the delegated puzzle is signed, and not its solution. Wallets are expected to sign a quoted list of conditions, `(q . conditions)`, and pass a nil solution.

### `p2_hybrid`

Curried arguments: `VERIFIER`, `GENESIS_CHALLENGE`, `BLS_PUBLIC_KEY`, `PUBLIC_KEY`.

Solution: the same as `p2_pq`.

It's `p2_pq` with one more condition after the first: `(AGG_SIG_ME BLS_PUBLIC_KEY delegated_puzzle_hash)`. The hash-based message is the same as for `p2_pq`.

### `pq_member`

A member puzzle for the vaults of CHIP-0043, with the interface of `secp256r1_member`.

Curried arguments: `VERIFIER`, `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Arguments from the vault and the solution: `(delegated_puzzle_hash my_coin_id signature)`.

It verifies the signature and returns `((ASSERT_MY_COIN_ID my_coin_id))`. The members of one vault can be of different profiles.

### `pq_member_puzzle_assert`

`pq_member` for a signature that's made before the coin exists, like the other `_puzzle_assert` members of CHIP-0043.

Curried arguments: `VERIFIER`, `GENESIS_CHALLENGE`, `PUBLIC_KEY`.

Arguments from the vault and the solution: `(delegated_puzzle_hash my_puzzle_hash signature)`.

The message has `my_puzzle_hash` in the place of the coin's id, and the puzzle returns `((ASSERT_MY_PUZZLEHASH my_puzzle_hash))`. The signature authorizes the delegated puzzle for every coin with that puzzle hash. A vault keeps its puzzle hash from spend to spend, so the delegated puzzle has to prevent the replay itself.

### `pq_m_of_n_member`

M of N keys of one profile in one member puzzle.

Curried arguments: `VERIFIER`, `GENESIS_CHALLENGE`, `M`, `PUBLIC_KEYS` (a list).

Arguments from the vault and the solution: `(delegated_puzzle_hash my_coin_id signatures)`.

`signatures` has one item for each key, in the order of `PUBLIC_KEYS`: a signature, or nil for a key that doesn't sign. Each key signs the message of `pq_member`. The puzzle raises if a signature that's given doesn't verify, or if fewer than `M` are given, and returns `((ASSERT_MY_COIN_ID my_coin_id))`.

A vault SHOULD use this in place of `pq_member` puzzles under the m of n puzzle of CHIP-0043. That puzzle reveals every member that signs, and so one copy of the verifier for each. A 2 of 3 spend with SHRINCS keys costs about a quarter as much with this member (see [Costs](#costs)). What it gives up is that the keys that don't sign stay hidden, and that members of different profiles can be mixed.

### Post-quantum vaults

CHIP-0043 is the standard for vaults. The vault that wallets use is a singleton whose inner puzzle is a CHIP-0043 puzzle; coins that it holds have a `singleton_member` puzzle and are spent by a message from the singleton; and a recovery key is a member under restrictions, which let it move the vault only to a 1 of 2 of the same custody and a new key that has to wait.

Of those parts, only the members that verify a signature depend on a key: BLS, secp256k1, secp256r1, passkey and EIP-712 members, all of which a quantum computer forges. The singleton, the m of n puzzles, `singleton_member`, the message, and the restrictions (`enforce_dpuz_wrappers`, `force_1_of_2_w_restricted_variable`, `timelock`, `prevent_condition_opcode`, `prevent_multiple_create_coins`) contain no key and need no change.

A vault is post-quantum when every path that can spend it ends in members of this CHIP. One other member on any path that can spend alone, or that can meet a threshold with other such members, leaves the vault only as safe as that member. That includes the recovery key.

A vault of today becomes post-quantum by a spend that recreates it with new custody, which its current keys sign. Its launcher id stays the same, and so do the puzzle hashes of the coins that it holds.

Vaults also remove the main operational risk of this CHIP for the keys that matter most. A member key belongs to one device, which is what makes a stateful counter trustworthy.

### `pq_pool_member_innerpuz` and `pq_pool_waitingroom_innerpuz`

These are `pool_member_innerpuz` and `pool_waitingroom_innerpuz` with two changes: `VERIFIER` and `GENESIS_CHALLENGE` are curried in first, and the owner's BLS public key is a hash-based public key, whose signature is one more argument at the end of the solution. They run under the unchanged singleton top layer (version 1.0, which passes truths), launcher and `p2_singleton_or_delayed_puzhash`.

| Puzzle | Curried arguments | Solution |
| --- | --- | --- |
| Member | `VERIFIER GENESIS_CHALLENGE POOL_PUZZLE_HASH P2_SINGLETON_PUZZLE_HASH OWNER_PUBLIC_KEY POOL_REWARD_PREFIX WAITING_ROOM_PUZZLE_HASH` | `(truths p1 pool_reward_height signature)` |
| Waiting room | `VERIFIER GENESIS_CHALLENGE POOL_PUZZLE_HASH P2_SINGLETON_PUZZLE_HASH OWNER_PUBLIC_KEY POOL_REWARD_PREFIX RELATIVE_LOCK_HEIGHT` | `(truths spend_type p1 p2 signature)` |

Absorbing a pool reward is unchanged, and takes no signature. Leaving takes the owner's signature, where the coin of the message is the singleton's id from the truths, which the singleton asserts. The `AGG_SIG_ME` condition of the original puzzles is gone from the output; the other conditions are the same.

### Key derivation

Every address has its own key, derived from the wallet's master seed with the label of its profile:

```
master_seed  = the 64 byte BIP-39 seed of the mnemonic, with an empty passphrase
profile_seed = HMAC-SHA512(key = label, data = master_seed || be32(account) || be32(index))
```

The profile makes a key from `profile_seed`, as its section says. Account 0 is the wallet's default account. Since a key can't be derived from another public key, a wallet can't be watched from a single public key.

For `p2_hybrid`, the BLS key of an index is the wallet's existing unhardened key of that index (`m/12381/8444/2/index`).

Test vectors, for the mnemonic of 23 times `abandon` followed by `art`, account 0, on mainnet:

| Profile | Index | Profile seed (as the profile uses it) | Public key | `p2_pq` address |
| --- | ---: | --- | --- | --- |
| SHRINCS | 0 | `7ea99cc3dd57fc558cadba402d643974f75b43ea36ed0f59fd0363ff46436b0d3665fe23dc738c5701b8846988cd513f` | `3665fe23dc738c5701b8846988cd513f43dc259eccf38e1d95372ae9c8222f9c9dd033ce25bc7ea3b5d111190532d54d` | `xch1j0fuyhtad63fld3rr7y9p0hejtlt96c0c2m3cq9hn86jt5fdlwxs04tzrh` |
| SHRINCS | 1 | `db514156fbdc10ff7c766b746131eb26aff0da5c7e9187b23319aab68e2dc674097d76f39a28a66dc88780c65687a5f5` | `097d76f39a28a66dc88780c65687a5f5df55fba3916ae653d77c6383e835c25b3daff9d091bb3d356067d4ed1ea2333a` | `xch18qhjrhuxqce30fp8g77pr9c5ljhk8s2qeu60xx9nrsy0jv7spmlqhyq6aa` |
| SPHINCS- | 0 | `ec3b85be72daca38852d4c823b5a7998cf4413785b02461561bc001fc2694125` | `ff79b464cf1a5fb0366174a4f3e15c61784f2699e49d98991b509f110539ac35` | `xch1tu684ejaec09eq289j84yt3fjsxfk9kpvyyxjzxjxaluf0htl6xs709g0v` |
| SPHINCS- | 1 | `6fceeb6c46c79f908b7c54475293ee58c991c20a1f4dd73df3cdcf2820d1bec8` | `2db9ba82f93c517027988b902c75dc354856c877e0366c1a7839129f57f3109a` | `xch1r6cvevjxkrgymc7t39j5twxelur2a2trg82y86afhv7tf54km85sagfqfv` |

### Rules for wallets

A wallet MUST recognize a `p2_pq`, `p2_hybrid`, `pq_member` or pool puzzle as post-quantum only if its verifier is the verifier of a profile that the wallet knows, by tree hash.

For a stateful profile, a signature is safe only if its counter is never used for another message. A wallet MUST:

1. Write the next counter of a key to durable storage before it releases a signature that uses the current one. A crash can waste a counter; it must never reuse one.
2. Sign on the stateless path whenever it can't be sure of a key's counter. That includes after a restore from the mnemonic, after a restore from a backup, and when another device may have signed with the same key.
3. Never infer a counter from the blockchain. A signature can be made and never confirmed.

A wallet SHOULD use a new address for change, as wallets do today. A SHRINCS key that signs only a few times never needs a large stateful signature, and its 256 stateful signatures never run out. A wallet that replaces a transaction, such as to raise its fee, signs a new message and uses a new counter.

A wallet that needs its spends to happen together MUST say so in the conditions it signs (see [Security](#signatures-arent-aggregated)).

### Costs

Measured by [`poc/costs.py`](../poc/costs.py) for a spend that creates one coin, under today's rules. The total is the cost of running the puzzle, 12,000 for each byte of the puzzle and of the solution, and the cost of the conditions. A block has a cost of 11 billion.

| Spend | Puzzle bytes | Solution bytes | Execution cost | Total cost | Share of a block | Spends in a block |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard puzzle today (BLS) | 291 | 52 | 18,096 | 7,134,096 | 0.06% | 1,541 |
| `p2_pq`, SHRINCS, stateful, counter 0 | 4,149 | 635 | 3,703,694 | 62,911,694 | 0.57% | 174 |
| `p2_pq`, SHRINCS, stateful, counter 255 | 4,149 | 4,706 | 8,212,260 | 116,272,260 | 1.06% | 94 |
| `p2_pq`, SHRINCS, stateless | 4,149 | 5,864 | 25,687,037 | 147,643,037 | 1.34% | 74 |
| `p2_pq`, SPHINCS- | 3,953 | 3,781 | 13,015,461 | 107,623,461 | 0.98% | 102 |
| `p2_hybrid`, SHRINCS, stateful, counter 0 | 4,244 | 635 | 3,704,340 | 65,252,340 | 0.59% | 168 |
| `pq_member` alone, SHRINCS, stateful, counter 0 | 4,043 | 620 | 3,687,370 | 59,643,370 | 0.54% | 184 |
| `pq_member` alone, SPHINCS- | 3,847 | 3,766 | 12,999,436 | 104,355,436 | 0.95% | 105 |
| 2 of 3 vault, SHRINCS, three `pq_member` under the m of n puzzle | 926 | 9,410 | 170,413,875 | 296,245,875 | 2.69% | 37 |
| 2 of 3 vault, SHRINCS, one `pq_m_of_n_member` | 4,554 | 1,190 | 7,399,627 | 78,127,627 | 0.71% | 140 |

A first stateful SHRINCS spend costs about 9 times a standard spend, a SPHINCS- spend about 15 times, and a stateless SHRINCS spend about 20 times. The execution cost of a stateless SHRINCS signature varies from signature to signature.

Hard fork 2 changes how bytes are charged: a transaction pays for each distinct subtree of its spends once. Measured by [`poc/hf2_spends.py`](../poc/hf2_spends.py) and [`poc/costs_hf2.py`](../poc/costs_hf2.py), which validate spend bundles as the mempool does (chia_rs 0.55, with the constants of chia-blockchain's main branch and hard fork 2 at height 0), in millions:

| Spend bundle | One coin, today | One coin, hard fork 2 | Each further coin, today | Each further coin, hard fork 2 |
| --- | ---: | ---: | ---: | ---: |
| Standard puzzle (BLS) | 7.7 | 9.3 | 8.6 | 4.9 |
| `p2_pq`, SHRINCS, counter 0 | 63.5 | 80.2 | 64.4 | 17.8 |
| `p2_pq`, SHRINCS, counter 255 | 116.8 | 137.3 | 117.7 | 74.9 |
| `p2_pq`, SHRINCS, stateless | 145.8 | 179.8 | 148.9 | 121.6 |
| `p2_pq`, SPHINCS- | 108.2 | 130.4 | 109.0 | 70.1 |

Each coin of these bundles is at its own address, with its own key. The figures for one coin include the bytes of the bundle itself, so they're a little above the table before, and the stateless figures vary from signature to signature. Different puzzles of one profile share their verifier as well: a `p2_pq` coin and a `p2_hybrid` coin cost 102.3 million together under hard fork 2, against 162.8 million apart.

## Test Cases

The tests are in [`tests`](../tests), and run with `pytest`. Those that spend coins do it on chia-blockchain's simulator, through the mempool and into a block, under today's rules.

| File | What it shows |
| --- | --- |
| `test_shrincs_verifier.py` | The Rue verifier and the Chialisp verifier agree on the 18 valid vectors of chialisp-shrincs, on its 2 rejected vectors, and on 20 mutations of each valid vector |
| `test_sphincs_minus_verifier.py` | The SPHINCS- verifier compiles to its published bytes; on the 5 vectors of chialisp-sphincs-minus, it accepts each signature with its exact cost and rejects any other cost, and rejects mutations of the key, message and signature; the verifier outside the guard runs only with keccak256 allowed outside it |
| `test_p2_pq.py` | Stateful and stateless SHRINCS spends; counters are never reused across restarts; a signature is rejected for another delegated puzzle, coin, network or key; signed conditions tie spends together; `p2_hybrid` needs both signatures; a SPHINCS- spend, which is rejected with a cost off by one either way, with the signature of another delegated puzzle, or with a SHRINCS signature; a verifier that returns anything but nil is refused |
| `test_vault.py` | A 2 of 3 vault of two SHRINCS members and a SPHINCS- member under the unchanged vault puzzles, spent by a SHRINCS and a SPHINCS- signature |
| `test_pq_vault.py` | A vault as wallets use them, with SHRINCS keys only: a singleton launched with a 2 of 3 `pq_m_of_n_member` and a restricted recovery key; a coin of the vault spent by its message; one key, or a key that isn't a member, refused; the recovery key refused when it pays itself or sends a message; a recovery started, cancelled by the custody keys, started again and finished after the wait, and not before; `pq_member_puzzle_assert` |
| `test_pool.py` | A plot NFT launched from a `p2_pq` coin: it absorbs rewards, leaves for the waiting room, waits out the lock, and joins another pool, and can't do so without the owner's signature. A plot NFT of today, with a BLS owner key, moves to a SHRINCS owner key and keeps absorbing rewards at its unchanged puzzle hash |
| `test_composition.py` | A CAT issued, sent and spent with `p2_pq` inner puzzles; a clawback between two `p2_pq` wallets, clawed back and claimed |
| `test_keys.py` | The derivation vectors above, for both profiles |

## Reference Implementation

The reference implementation is this repository:

* [`puzzles`](../puzzles): the Rue sources, compiled hex and tree hashes. `shrincs.rue` is the SHRINCS verifier, `pq.rue` is the verifier interface and the signed message, and each other file with a `main` is a puzzle.
* [`verifiers/sphincs-minus`](../verifiers/sphincs-minus): the SPHINCS- verifier, its guard, their compiled hex and tree hashes, and the vectors of chialisp-sphincs-minus.
* [`signers/sphincs-minus`](../signers/sphincs-minus): a small program that signs with upstream's SPHINCS- signer, from a profile seed.
* [`poc/pqchip`](../poc/pqchip): Python drivers for the proofs of concept, which include the key derivations, a SHRINCS signer that keeps its counters on disk, and the cost of the SPHINCS- guard.
* [`vendor`](../vendor): the Chialisp SHRINCS verifier and its vectors, and the reference signer of the SHRINCS draft, at pinned revisions.

The drivers aren't a wallet. The signers are reference and demonstration code, and nothing protects their secret keys.

## Security

### What this CHIP protects, and what it doesn't

It protects coins held under its puzzles, with the verifier of one of its profiles, from an attacker who can forge BLS, secp256k1 and secp256r1 signatures. It doesn't protect:

* **Consensus.** Plot and farmer keys are BLS, so the same attacker could sign a different foliage for a block that another farmer won. The VDF is a class group VDF, which a quantum computer also breaks. Those need a hard fork, and are covered by the [consensus CHIP](chip-post-quantum-consensus.md).
* **Coins under other puzzles**, including every coin that exists today.
* **Farming rewards before they're absorbed**, to the extent that winning a block depends on BLS keys. A plot NFT with a hash-based owner key protects who can move the plot NFT between pools, and nothing else.
* **Authentication to a pool**, which uses a BLS key outside the blockchain. The consensus CHIP says what the pool protocol needs.

### The verifiers and the schemes are unaudited

SHRINCS is a draft, and SPHINCS- is a research prototype. Neither scheme, nor any of the verifiers here, has had a cryptographic review. The SHRINCS port is tested against the Chialisp verifier on vectors from the reference implementation, which shows that the two agree, and not that either is right. A coin locked to a puzzle of this CHIP stays locked to the verifier it was created with: a fixed verifier is a new profile, with new addresses, and the coins have to move. Nobody should hold real funds under these puzzles before an audit, and `p2_hybrid` exists so that wallets have a safe default in the meantime.

### Unknown verifiers

Any program can be curried as a verifier, so a `p2_pq` puzzle is only as strong as its verifier. A verifier that returns nil for every signature makes a coin that anyone can spend, under a puzzle hash that looks like any other. That's no new risk to a coin's owner, who chose the puzzle, but it is to anyone who judges a coin or a plot NFT by its puzzle: wallets, pools and indexers MUST check the verifier's tree hash against the profiles they know, as the rules for wallets say.

### Reusing a counter

A stateful SHRINCS signature uses a one-time key. Two signatures of different messages with one counter give an attacker enough to forge others. This is the main operational risk of the SHRINCS profile, and the signing rules exist for it. The most likely way to break them is to use one mnemonic in two wallets. A wallet can't know that it's the only one, so wallets SHOULD treat stateful signing as something the user turns on for a device, and sign statelessly, or use SPHINCS-, otherwise.

### The cost of the SPHINCS- guard isn't signed

Whoever includes a SPHINCS- spend chooses the cost that its guard declares. A wrong cost makes the spend fail before hard fork 2, and is ignored after it, so changing the cost can't change what the spend does.

### Signatures aren't aggregated

A BLS spend bundle has one aggregate signature, and its spends can't be pulled apart. A hash-based signature is in the solution of its spend, and anyone who sees the bundle can include that spend without the others. A wallet that needs its spends to happen together MUST say so in the conditions it signs, with `ASSERT_CONCURRENT_SPEND` or announcements. Offers already do this.

For the same reason, a spend is public before it's confirmed, with its signature. That's safe: the signature authorizes one delegated puzzle for one coin, which is all that an observer can do with it.

### Replay

The message commits to the coin's id, and a coin is spent once, so a signature can't be used again. It commits to the genesis challenge, so a signature for a coin on one network can't be used on a fork or a testnet that shares the coin. The domain keeps a signature for one puzzle of this CHIP from being accepted by another, should a key be used in both.

### The solution of the delegated puzzle isn't signed

As with the standard puzzle, whoever includes the spend chooses the solution of the delegated puzzle. A delegated puzzle that reads its solution has to be safe for any solution.

### Key exposure

A hash-based public key is revealed when its first coin is spent, like a BLS key. Unlike a BLS key, knowing it isn't known to help a quantum attacker: forging a signature takes breaking the hash function as the scheme uses it, truncated to 128 bits. Each scheme states the security level that it claims, and this CHIP inherits it.

### Open questions

* Whether the default should be `p2_hybrid` or `p2_pq`, and for how long.
* Whether a wallet should ever sign statefully by default, or default to SPHINCS-.
* Whether observer (watch-only) wallets need a standard way to export a list of public keys.
* How pools should recognize and accept the plot NFT puzzles, and their verifiers.
* Who decides which profiles are standard, and how a broken profile is retired.
* Whether the SHRINCS draft will change its parameters or wire format before it's final, which changes the SHRINCS profile.
* Extending the signer protocol and WalletConnect to return signatures that go in a solution.

## Additional Assets

* [SHRINCS BIP draft, revision a5891ec5](https://github.com/SHRINCS/shrincs-bip/blob/a5891ec5b360a732c097e1d6af1ae59515a2560a/SHRINCS.md)
* [chialisp-shrincs](https://github.com/bramcohen/chialisp-shrincs), the Chialisp verifier that the Rue verifier is ported from
* [SPHINCS- at 55b2f3e2](https://github.com/nconsigny/SPHINCS-/tree/55b2f3e25d8d7cc0df33ccdb13becca1a168b26f), the scheme, its Solidity verifier and its signer
* [chialisp-sphincs-minus](https://github.com/emlowe/chialisp-sphincs-minus), the Chialisp SPHINCS- verifier, which runs today inside a `softfork` guard

## Copyright

Copyright and related rights waived via [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
