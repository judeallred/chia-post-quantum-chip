CHIP Number   | 
:-------------|:----
Title         | Post-quantum consensus: farming keys and the delay function
Description   | Replaces the BLS signatures of farming with SHRINCS signatures without making farmers plot again, and sets out what has to replace the class group VDF.
Author        | [Jude Allred](https://github.com/judeallred)
Editor        | 
Comments-URI  | 
Status        | 
Category      | Standards Track
Sub-Category  | Consensus
Created       | 2026-12-04
Requires      | [0048](https://github.com/Chia-Network/chips/pull/160), [0049](https://github.com/Chia-Network/chips/pull/161), [Post-quantum custody with SHRINCS](chip-post-quantum-custody.md)
Replaces      | 
Superseded-By | 

## Abstract

Chia's consensus depends on two things that a quantum computer breaks: the BLS keys that farmers and pools sign with, and the class group VDF that timelords run. This CHIP covers both, and it is at two levels of readiness.

**Farming keys are specified.** A farmer signs a block once, with a [SHRINCS](https://github.com/SHRINCS/shrincs-bip) key, in the foliage. The two signatures in the trunk are removed, because consensus needs them to be unique and no practical post-quantum signature is. New plots commit to the hash of a SHRINCS farmer key. Plots that exist today, if they have a pool contract, keep farming without being plotted again: their farmer registers a SHRINCS key on chain while BLS can still be trusted. Plots that name a pool's public key can't be carried over. Pool keys leave consensus altogether.

**The delay function is not specified.** No post-quantum VDF is ready to take the place of the class group VDF. This CHIP states what a replacement has to do, describes the two credible directions, proposes the shape it would have in a block, and names what has to be resolved first. The farming part can activate without it.

Both parts need a hard fork. The companion CHIP, [Post-quantum custody with SHRINCS](chip-post-quantum-custody.md), protects coins and plot NFTs and needs none.

## Motivation

A quantum computer that runs Shor's algorithm recovers the secret key of any BLS public key, and computes the order of any class group. For Chia that means:

* **Rewards can be redirected.** A plot's public key is in every block that the plot wins. An attacker who has the secret key of a plot key can't win blocks with it, because that takes the plot. But when the farmer announces a winning block, the attacker can sign a different foliage for the same proof of space: one that pays the farmer's reward and the fees to the attacker, with the attacker's choice of transactions.
* **Pool rewards can be redirected**, for plots that name a pool public key, in the same way.
* **Time can be faked.** With the order of the class group, the output of the VDF takes a few multiplications in place of millions of sequential squarings. An attacker who evaluates the VDF much faster than the timelords do can extend a private chain faster than the honest chain grows, with far less space than the network has.

The third is the most severe and the hardest to fix. The first two are fixed by this CHIP's farming part.

Farmers hold exabytes of plots, and plotting them again is the cost that would stop a migration. So the design goal of the farming part is that a farmer with pool-contract plots changes a key and signs a transaction, and plots nothing.

The new proof of space (CHIP-48, CHIP-49) hasn't activated: its fork height isn't set. It keeps today's BLS plot key. If the 32 byte farmer commitment of this CHIP were allowed in that format from its first day, nobody would ever have to make a plot of the new format that depends on BLS.

## Backwards Compatibility

This is a hard fork, in up to three steps (see [Activation](#activation)). Until the last step of the farming part, blocks signed with BLS keys stay valid, and nothing changes for a farmer who does nothing. After it:

* A plot with a pool contract farms if its farmer registered in time. Otherwise it has to be plotted again.
* A plot that names a pool public key can't farm. This is every plot from before plot NFTs, and any plot of the new format that was made that way.
* Harvesters no longer sign. The farmer's key signs alone.
* Pools have to accept SHRINCS keys in the pool protocol, and plot NFTs have to move to the inner puzzles of the custody CHIP, which they can do without new plots.

## Rationale

### Why the signatures leave the trunk

A block has four signatures by the plot key. Two of them, of the challenge chain's and the reward chain's signage points, are in the trunk: their hashes are inputs to the challenges that come after ([how they're used](#the-signatures-of-a-block-today)). The Green Paper requires that signatures in the trunk be unique, so that a farmer can't make several and keep the one whose challenge they like best. A BLS signature is unique. A SHRINCS signature isn't: the signer picks a counter and a path, and every hash-based and lattice signature in use has some such choice. Ethereum met the same problem with its randomness and [replaced the signature](https://eips.ethereum.org/EIPS/eip-8321).

This CHIP takes the signatures out of the trunk. What they provide there is that only the holder of the plot key can extend the chain with a proof of space. The foliage signature provides the same: without it there's no valid block, and it commits to the unfinished reward chain block, and through it to the proof of space and both signage points. What the trunk loses is a value that only the farmer could compute. The proof of space already is one, since nobody else has the plot.

The alternatives considered:

* **A unique hash-based signature**: SLH-DSA without its randomizer, with the verifier checking that the key and the message alone select the leaf. It's possible, and it's a new scheme, with a weaker bound against an attacker who chooses messages. A new signature scheme in the trunk is a larger risk than no signature.
* **A commit and reveal chain** in each plot, as Ethereum proposes. It gives a unique value that only the farmer knows, which the trunk doesn't need, and it adds state to every plot.

This is the change in this CHIP that most needs review by the people who designed the three chains.

### Why SHRINCS, and one signature

SHRINCS is the signature of the custody CHIP, so a node, a wallet and a farmer need one post-quantum verifier. It rests on SHA-256 alone. Its stateful signatures are small, and when the state runs out or can't be trusted it signs without state, which suits a farmer: a key that wins a few blocks a year never leaves the small signatures, and a farm that wins many pays about 5.8 kB a block.

Four signatures become one. The four BLS signatures cost 384 bytes together; four SHRINCS signatures would cost up to 23 kB. The one signature covers the hashes of the foliage block data and of the foliage transaction block, which between them commit to everything that the four did.

### Why a plot commits to a hash of the key

A plot of today commits to a 48 byte BLS key that's the sum of a local key in the plot and the farmer's key. Neither part of that carries over: there's no way to add two hash-based keys, and the local key did only two things. It made every plot's id different, which the plot index and the group of the new format do. And it kept the farmer's key off the harvester, which is still so: the harvester finds proofs and the farmer signs.

The commitment is 32 bytes, so a group id made from it can't be mistaken for one made from a 48 byte key.

### Why existing plots can be carried over, and which

A plot's id is a hash of its plot key, so the plot key can't be swapped. What can change is the rule for who signs for it, if the plot key can be tied to a new key in a way that a quantum computer can't fake. Something made before quantum computers has to do the tying: a registration, signed by the farmer's BLS key and put on chain while that still means something.

The registration is by farmer key and not by plot key, because a farmer has one farmer key and may have a hundred thousand plots. So a block has to show which farmer key its plot key was made from. For a plot with a pool contract it can. Its plot key is

```
plot_key = local_key + farmer_key + taproot_key
taproot_key = the public key of key_gen(sha256(local_key + farmer_key || local_key || farmer_key))
```

The taproot key is derived from a hash of the other two, which makes the plot key a commitment to them. To open it to a farmer key of their own, an attacker needs a local key whose taproot key makes up the difference exactly. Being able to take discrete logarithms doesn't help find one: it's a search over a hash, which costs a quantum computer about 2^127 evaluations.

A plot that names a pool public key has no taproot key. Its plot key is `local_key + farmer_key`, and anyone who knows its secret key can split that sum any way they like ([`test_consensus.py`](../tests/test_consensus.py) does it). Those plots can't be carried over.

The alternative was a proof, in zero knowledge, that the farmer knows the mnemonic that the farmer key was derived from. It needs no deadline, and it needs a proof system in consensus that Chia doesn't have.

### Why the registry is a root

Consensus could look registrations up in the coin set. Then validating a header would need the coin set, which light clients and weight proofs don't have. With a root that's fixed when registration closes, a block carries its own proof of registration (640 bytes for a million farmer keys) and a header is still validated on its own.

### Why pool keys leave consensus

A plot NFT's rewards go to a puzzle hash, and no pool key signs anything in the block. That's already the post-quantum design. Only plots that name a pool public key need the pool to sign the pool target, and they can't be carried over anyway.

### Why the delay function isn't specified

See [The delay function](#the-delay-function). In short: the constructions that are post-quantum are either not unique, not practical, or not yet trusted to be sequential.

## Specification

The keywords MUST, MUST NOT, SHOULD and MAY are to be read as in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119).

### The signatures of a block today

For reference, with the fields of `chia_rs` and the checks of `validate_unfinished_header_block` in chia-blockchain 2.7.6:

| Field | In | Signs | Key | In the trunk |
| --- | --- | --- | --- | --- |
| `challenge_chain_sp_signature` | `RewardChainBlock` | The challenge chain signage point | Plot | Yes: it's hashed into `ChallengeBlockInfo`, the challenge of the infused challenge chain, and into the reward chain |
| `reward_chain_sp_signature` | `RewardChainBlock` | The reward chain signage point | Plot | Yes: it's hashed into the reward chain |
| `foliage_block_data_signature` | `Foliage` | The hash of `FoliageBlockData` | Plot | No |
| `foliage_transaction_block_signature` | `Foliage` | The hash of the foliage transaction block | Plot | No |
| `pool_signature` | `FoliageBlockData` | The pool target | Pool | No |

The plot key is `ProofOfSpace.plot_public_key`. The pool key is `ProofOfSpace.pool_public_key`, which is absent when the plot has a pool contract.

### Farmer keys

A farmer key is a SHRINCS public key of 48 bytes. Its commitment is

```
farmer_commitment = sha256("CHIP-PQ2:farmer" || shrincs_public_key)
```

A farmer key is derived as in the custody CHIP, with account `0x80000000` and index 0 for a farmer's first key. A farmer MAY use one key for all of their plots.

The parameters of the stateful tree are an [open question](#open-questions). The reference models use the tree of the custody CHIP, which has 256 stateful signatures.

### New plots

A plot of the new format (CHIP-48) MAY commit to a farmer commitment in place of a plot public key. Its group id is the formula of CHIP-49 with the commitment where the key is:

```
group_id = sha256(strength || farmer_commitment || pool_contract_puzzle_hash)
plot_id  = sha256(group_id || plot_index || meta_group)
```

`strength` is 1 byte, `plot_index` 2 bytes and `meta_group` 1 byte, as in CHIP-49. Such a plot MUST have a pool contract puzzle hash. A farmer who doesn't pool uses the puzzle hash of a plot NFT that farms for itself, or of any puzzle that they can spend.

In a block of such a plot, `ProofOfSpace` has `farmer_commitment` (32 bytes) and has neither `plot_public_key` nor `pool_public_key`.

### Registered plots

A plot is registered if its plot key has a taproot key and the farmer key that it was made from is in the registry.

#### Registration

A registration is the spend of a coin whose puzzle is [`farmer_registration`](../puzzles/farmer_registration.rue), in a block from `REGISTRATION_OPEN_HEIGHT` up to and not including `REGISTRATION_CLOSE_HEIGHT`.

Curried arguments: `FARMER_PUBLIC_KEY` (the BLS farmer key), `COMMITMENT` (a farmer commitment).

The puzzle takes no solution and returns `((AGG_SIG_ME FARMER_PUBLIC_KEY COMMITMENT))`. The blockchain checks the signature as it checks any other, so no rule of consensus verifies a registration: nodes read the two arguments from the puzzle reveal of a spend that's in a block. The coin's amount becomes a fee.

The first registration of a farmer key, in the order of blocks and of spends in a block, is the one that counts. Later ones are ignored.

#### The registry root

When registration closes, the registrations are sorted by the bytes of their farmer keys, and

```
leaf = sha256("CHIP-PQ2:registry-leaf" || farmer_public_key || farmer_commitment)
node = sha256("CHIP-PQ2:registry-node" || left || right)
```

A node without a sibling moves up a level unchanged. The root of an empty registry is 32 zero bytes. The root is committed in the first block at or after `REGISTRATION_CLOSE_HEIGHT`, and it's fixed from then on.

#### A block of a registered plot

`ProofOfSpace` keeps `plot_public_key`, since the plot id is a hash of it, and `pool_contract_puzzle_hash`. The block's authorization adds:

| Field | Size | |
| --- | ---: | --- |
| `local_public_key` | 48 | The plot's BLS local key |
| `farmer_public_key` | 48 | The BLS farmer key |
| `farmer_shrincs_key` | 48 | The registered SHRINCS key |
| `registry_proof` | 32 a level, and 1 bit a level | The sibling hashes from the leaf to the root, and which side each is on |

A node MUST check that:

1. `plot_public_key` equals `local_public_key + farmer_public_key + taproot_key`, with the taproot key derived from the two as above.
2. The leaf of `farmer_public_key` and the commitment of `farmer_shrincs_key` hashes up to the registry root along `registry_proof`.
3. The block's signature verifies with `farmer_shrincs_key`.

### The farmer's signature

A block farmed under this CHIP has one signature by the farmer's SHRINCS key, in the foliage, of

```
message = sha256("CHIP-PQ2:block" || foliage_block_data_hash
                 || foliage_transaction_block_hash || genesis_challenge)
```

`foliage_transaction_block_hash` is 32 zero bytes for a block that isn't a transaction block. `foliage_block_data_signature` and `foliage_transaction_block_signature` are absent.

In such a block `challenge_chain_sp_signature` and `reward_chain_sp_signature` are absent, and they're left out of the hashes of `ChallengeBlockInfo` and `RewardChainBlock`. The check that no two blocks at one signage point have the same `ChallengeBlockInfo` stays as it is, and with nothing in that hash that a farmer chooses, it's stricter than before.

`pool_signature` is absent, and `pool_target.puzzle_hash` MUST equal the plot's pool contract puzzle hash, as for a plot with a pool contract today.

A farmer signs with a counter under the signing rules of the custody CHIP. A farm that runs its farmer key on more than one machine MUST sign without state, or give each machine its own farmer key and its own plots.

### Harvesters

A harvester returns proofs of space and signs nothing. `RequestSignatures` and its response leave the harvester protocol for these plots.

### Pools

Nothing about pooling is in a block. Outside the block:

* **Plot NFTs** move to `pq_pool_member_innerpuz` and `pq_pool_waitingroom_innerpuz` of the custody CHIP. The launcher id and the `p2_singleton` puzzle hash stay the same, and those are what plots commit to, so no plot changes. The BLS owner key signs the move once, so it has to happen while BLS can be trusted.
* **The pool protocol** authenticates a farmer with the owner key and an authentication key, and a partial carries a plot signature aggregated with an authentication signature. A farmer sends a partial every few minutes, which is too often for stateful signatures. A pool SHOULD have the farmer sign in with a stateless SHRINCS signature of the owner key and then authenticate partials with a session key. A partial needs no plot signature: its proof of space commits to the plot NFT. The messages belong in a revision of the pool protocol, and [CHIP-59](https://github.com/Chia-Network/chips/pull/203) is where a SHRINCS member for pooling belongs.

### The delay function

This section isn't a specification. It says what the specification has to achieve.

#### What a quantum computer does to the class group VDF

Computing the order of a class group is an instance of the problem that Shor's algorithm solves. With the order, the exponent `2^T` reduces modulo the order and the output takes about as many multiplications as the discriminant has bits, so the function isn't sequential. The proofs also stop being sound, since they rest on roots being hard to find in a group of unknown order. [A survey of class group cryptography](https://ir.cwi.nl/pub/31559/Imaginary-Quadratic-Class-Groups-and-a-Survey-of-Time-Lock-Cryptographic-Applications.pdf) gives the cost only asymptotically: qubits linear in the size of the discriminant, as for factoring a number of that size. Nobody has published a concrete estimate for 1,024 bits.

Chia derives a new discriminant for every VDF. That helps against a slow quantum computer, which has to find each order before the VDF it belongs to is finished. It doesn't help against one that's fast enough, and it doesn't help against rewriting history.

#### Requirements

A replacement MUST:

1. **Have one output** for each challenge and number of iterations. Outputs become challenges, so a second valid output is something to choose from. This rules out proofs of sequential work, which are post-quantum, small and well understood, and [aren't unique](https://eprint.iacr.org/2019/663).
2. **Stay sequential against a quantum computer**, and against many processors. Chia tolerates an attacker whose VDF is somewhat faster than the timelords'. What the function has to bound is that factor.
3. **Need no trusted setup.**
4. **Be checked by a full node on ordinary hardware**, in much less time than a block takes, for all three chains.
5. **Have its proof ready soon after its output**, since a block can't be infused without it.
6. **Keep the interface** of a challenge, a number of iterations and an output, so that the three chains, signage points and infusion work as they do.

It SHOULD have a proof small enough for every block, or one that can be made small later, as compact proofs are made by blueboxes today.

#### Candidates

| Construction | Unique | Post-quantum | Where it stands |
| --- | --- | --- | --- |
| An algebraic permutation, iterated, such as [MinRoot](https://eprint.iacr.org/2022/1626) and [VeeDo](https://medium.com/starkware/presenting-veedo-e4bbff77c7ae): slow roots one way, quick powers the other | Yes | Believed so for the function; the proof is hash-based | [Analysis in 2023](https://eprint.iacr.org/2024/873) found that roots can be computed faster with many processors: 20 times with 2^29 of them in a 256 bit field. The Ethereum Foundation [stopped recommending it](https://ethresear.ch/t/statement-regarding-the-public-report-on-the-analysis-of-minroot/16670) |
| A hash chain with a STARK of its computation | Yes | Yes, on hash assumptions alone | The most conservative assumption. The proof is hundreds of kB, and proving has to keep up with hashing, which nobody has shown for SHA-256 |
| Lattice: [Papercraft](https://eprint.iacr.org/2025/879) | Yes, if its argument is sound | Yes, on new assumptions | The only one with an implementation. Its authors report proofs of about 15 MB and hours of proving for minutes of delay |
| Isogenies | Yes | [The practical one isn't](https://eprint.iacr.org/2019/166); [the ones that are](https://eprint.iacr.org/2021/1289) have no implementation | Research |
| Proofs of sequential work | No | [Yes](https://arxiv.org/abs/2010.11658) | Ruled out by the first requirement, unless uniqueness can be enforced some other way |

#### The proposed shape

The direction that fits Chia best is the first or the second row, in two stages that mirror how VDF proofs work now:

1. **A block carries checkpoints.** The timelord records the state every so many iterations, which costs it nothing. A node checks each segment between two checkpoints, all of them in parallel. With an algebraic function, checking runs the quick direction, and is cheap. With a hash chain, checking is the same work as evaluating, and a node would need hardware in proportion to the timelords'.
2. **A succinct proof replaces the checkpoints later**, made by anyone, as blueboxes compact proofs today. A node that syncs checks the succinct proofs.

[`poc/pqchip/delay.py`](../poc/pqchip/delay.py) models stage 1 with the MinRoot iteration, to make the interface concrete: an output with checkpoints, a check that runs backwards, and rejection of any other output or checkpoint. In Python, evaluating takes about 90 times as long as checking. It is an illustration, with a function that the analysis above counts against.

#### What has to be resolved

* A delay function whose best parallel and quantum speedups are bounded by a factor that Chia's security argument can absorb. This is cryptanalysis that hasn't been done for any candidate at the size Chia would need.
* The gap between a timelord's hardware and a node's, which decides whether stage 1 is affordable.
* Whether a proof of sequential work can be used after all, with uniqueness enforced by full checks near the tip and sampled checks of history.

### Activation

| Step | What changes | Needs |
| --- | --- | --- |
| 1. Registration opens | The `farmer_registration` puzzle is defined, and nodes start recording registrations | A soft fork at most: the puzzle runs today |
| 2. `PQ_FARMING_HEIGHT` | Blocks MAY be authorized by a SHRINCS farmer key, for new plots and, once registration has closed, for registered plots. Blocks signed with BLS stay valid | A hard fork. It could be part of the fork that activates the new proof of space |
| 3. `BLS_SUNSET_HEIGHT` | Blocks MUST be authorized by a SHRINCS farmer key. Registration has closed before this | The same hard fork, with a later height |
| 4. The delay function | The class group VDF is replaced | A hard fork of its own, when there's a function to activate |

`REGISTRATION_CLOSE_HEIGHT` has to be before anyone can forge a BLS signature, and nobody will announce that they can. It SHOULD be set as early as farmers can reasonably be expected to act, and a farmer SHOULD register as soon as registration opens.

### Sizes

Measured by [`poc/costs.py`](../poc/costs.py). The bytes that authorize a block, including the plot key where there is one, against 432 today (a plot key and four signatures):

| Farmer's signature | New plot | Registered plot of today |
| --- | ---: | ---: |
| Stateful, first | 596 | 1,383 |
| Stateful, 256th | 4,667 | 5,454 |
| Stateless | 5,825 | 6,612 |

The registered plot's proof is for a registry of a million farmer keys. At 4,608 blocks a day, if every block had the largest of these, the chain would grow by about 10 GB a year more than it does.

## Test Cases

[`tests/test_consensus.py`](../tests/test_consensus.py) tests reference models of the rules, in [`poc/pqchip/consensus.py`](../poc/pqchip/consensus.py):

| Test | What it shows |
| --- | --- |
| `test_new_plot_is_bound_to_its_farmer_key` | A block of a new plot is valid with its farmer's signature, and not for another block, pool contract, strength or key |
| `test_block_message_covers_both_foliage_hashes` | The signed message changes with either foliage hash, with a missing one, and with the network |
| `test_plot_key_with_taproot_commits_to_the_farmer_key` | A plot key with a taproot key opens only to the keys it was made from. One without opens to any farmer key, given its secret key |
| `test_registered_plot` | Registrations are made by spending `farmer_registration` coins on chia-blockchain's simulator: one takes the farmer key's signature, and the first one counts. A block of a registered plot is valid, and isn't with another farmer's registration, another SHRINCS key, or an unregistered plot |
| `test_delay_function_has_one_output_and_is_quick_to_check` | The delay function's model rejects every output and checkpoint but the right ones, and checks in a fraction of the time it evaluates |

[`tests/test_pool.py`](../tests/test_pool.py) has `test_existing_plot_nft_moves_to_a_hash_based_owner`: a plot NFT with a BLS owner key moves to a SHRINCS owner key, and a reward farmed to its unchanged puzzle hash is absorbed.

## Reference Implementation

There is no implementation in a full node. This repository has the registration puzzle, reference models of the rules that the tests run, and the measurements above. The rules would be implemented in `chia_rs` (the block structures, the plot id, a native SHRINCS verifier) and chia-blockchain (header validation, the farmer and the harvester).

## Security

### What this CHIP rests on

* **SHRINCS**, which is a draft without a cryptographic review. See the custody CHIP.
* **The argument that the trunk needs no signature.** If it's wrong, the fix is a unique signature, which is a larger change.
* **The taproot commitment.** Opening a plot key to another farmer key is a search over SHA-256 composed with BLS key generation. That's believed to cost a quantum computer about 2^127 evaluations, and it deserves its own analysis.
* **A registration deadline that comes before the first forged BLS signature.** After the deadline, the registry is safe. Before it, an attacker who can forge BLS signatures can register a farmer key that isn't theirs, and the first registration counts.

### A registration reveals the farmer key

A farmer's BLS key isn't on chain today: blocks have plot keys. A registration publishes it. That's harmless while BLS holds. An attacker who can take a discrete logarithm in the time a transaction waits in the mempool could register a different SHRINCS key first. A farmer SHOULD register early, and check that their registration is the one in the registry before registration closes.

### A stolen or lost farmer key

A plot commits to its farmer key for good. If the key is stolen, the thief still needs the plots to farm, as today. If its stateful counters are reused, an attacker can forge its signatures, and then redirect the rewards of the blocks it wins: the farmer has to plot again under a new key. A farmer who isn't certain of their counters MUST sign without state.

### What the farming part doesn't fix

Until the delay function is replaced, a quantum computer that's fast enough breaks consensus whatever farmers sign with. The farming part closes the attacks that need the least from an attacker: forging one signature in the time a block takes to spread.

### Farmers who don't act

After `BLS_SUNSET_HEIGHT`, plots that aren't registered and aren't new stop farming. Netspace falls by however much that is, and difficulty adjusts. The time between the opening of registration and the sunset is what keeps that small.

## Open Questions

1. **Is the trunk safe without signatures?** See the rationale.
2. **Which tree for farmer keys?** 256 stateful signatures suit a small farmer. A large farm wins that many blocks in days. A balanced tree with 2^16 to 2^20 leaves keeps signatures under about 1 kB for the life of a farm, and makes key generation slow.
3. **Should the registry be one root, or a root per epoch?** One root is simple, and it means that after the deadline the only way in is new plots.
4. **Can the farmer commitment get into CHIP-48 before it activates?** It's a small change there, and a second migration if it comes later.
5. **Where is the registry root committed**, and how does a light client learn it?
6. **Is a zero knowledge proof of the mnemonic worth having** as a way in after the deadline?
7. **The delay function.** See [What has to be resolved](#what-has-to-be-resolved).

## Additional Assets

* [`puzzles/farmer_registration.rue`](../puzzles/farmer_registration.rue)
* [`poc/pqchip/consensus.py`](../poc/pqchip/consensus.py), [`poc/pqchip/delay.py`](../poc/pqchip/delay.py)
* [`tests/test_consensus.py`](../tests/test_consensus.py)

## Copyright

Copyright and related rights waived via [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
