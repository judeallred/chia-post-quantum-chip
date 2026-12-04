//! Signs for the SPHINCS- profile, with upstream's C13 signer (nconsigny/SPHINCS- 55b2f3e2).
//!
//!   sphincs-minus-signer keygen < seed
//!   sphincs-minus-signer sign <message hex>... < seed
//!
//! The seed is the 32 byte key seed of one address, in hex on stdin, which the CHIP derives from
//! the mnemonic. From it, keys are made as upstream's `keygen::from_mnemonic` makes them from its
//! own master seed. Prints JSON: {"public_key": hex, "signatures": [hex, ...]}.
//!
//! This is a test tool. Nothing protects the secret keys it computes.

use sphincs_c13_signer::hash::{self, U256};
use sphincs_c13_signer::{merkle, sphincs, u256_from_be};
use std::io::Read;
use std::process::exit;

const N: usize = 16;

fn keccak(parts: &[&[u8]]) -> U256 {
    hash::keccak256(&parts.concat())
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let mut input = String::new();
    std::io::stdin().read_to_string(&mut input).unwrap();
    let seed = hex::decode(input.trim()).expect("the seed must be hex");
    if seed.len() != 32 {
        eprintln!("the seed must be 32 bytes");
        exit(2);
    }

    let pk_seed = hash::mask_n(keccak(&[b"pk_seed", &seed]));
    let sk_seed = keccak(&[b"sk_seed", &seed]);
    let root = merkle::build_subtree_root(pk_seed, sk_seed, 1, 0);
    // The public key: the top 16 bytes of the public seed, then the top 16 bytes of the root.
    let mut public_key = hash::to_bytes32(pk_seed)[..N].to_vec();
    public_key.extend_from_slice(&hash::to_bytes32(root)[..N]);

    let messages = match args.get(1).map(String::as_str) {
        Some("keygen") if args.len() == 2 => &args[2..],
        Some("sign") => &args[2..],
        _ => {
            eprintln!("usage: sphincs-minus-signer keygen | sign <message hex>... < seed");
            exit(2);
        }
    };
    let signatures: Vec<String> = messages
        .iter()
        .map(|m| {
            let message: [u8; 32] = hex::decode(m).unwrap().try_into().expect("a message is 32 bytes");
            hex::encode(sphincs::sign(pk_seed, sk_seed, root, u256_from_be(&message)).unwrap())
        })
        .collect();
    println!("{}", serde_json::json!({"public_key": hex::encode(public_key), "signatures": signatures}));
}
