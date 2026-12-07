# qstate Swap and Post-Quantum Receipts

**Author:** tensorust
**Version:** 0.0.1
**Type:** tool
**Source:** https://github.com/Mattbusel/dify-plugin-qstate

Let a Dify agent or workflow price a token swap and hand the user an unsigned transaction for their own wallet, on EVM chains, Solana or across chains (including native BTC), then get a post-quantum receipt for the swap once it is on chain. Quotes come from [qstate swap](https://qstate.tensorust.com/#swap), which compares 0x, KyberSwap, Velora, CoW, Jupiter, Relay, LI.FI, deBridge and THORChain. Receipts are signed by the qstate notary with ML-DSA-87 (FIPS 204) **and** SLH-DSA-SHAKE-256f (FIPS 205), using the open-source [qstate](https://github.com/Mattbusel/qstate) Rust crate (checked against NIST ACVP vectors, fuzzed in CI).

The plugin holds no wallet and no key, and it never signs or sends anything. Nothing moves until the user signs the transaction in their own wallet.

## Tools

| Tool | What it does |
| --- | --- |
| Swap Quote | Best-price quote and an unsigned transaction built for the taker wallet. The quote itemises Tensorust's 0.85% integrator fee (`fee.amount`, `fee.recipient`), already deducted from the quoted output. Sanctioned wallets (OFAC SDN) are refused. |
| Swap Receipt | After the swap is sent: a notary receipt of the executed transaction, read from the chain. Failed transactions get none. |
| Verify Receipt | Checks both signatures of any qstate notary receipt and, for a batch item, its Merkle inclusion proof. |

All three tools are free to call and need no API key. The only cost is the 0.85% fee inside a swap the user chooses to sign.

## Setup

Install the plugin. There is nothing to configure. The plugin needs outbound HTTPS access to one host, `qstate.tensorust.com`; on a self-hosted Dify behind a firewall or proxy, allow that host.

## Usage

- Swap Quote takes the chain, the sell and buy tokens (address, or `native`), the amount in the sell token's base units (`1000000` = 1 USDC) and the taker wallet. Optional: destination chain and recipient for cross-chain swaps, slippage in basis points (default 50) and a fixed source.
- The result carries what the taker signs (`transaction`, or `steps` / an EIP-712 order for some routes) and a `next` line that says what to do with it. After the taker sends it from their own wallet, pass the transaction hash and the `quote_id` to Swap Receipt.
- Keep receipts exactly as issued. Verify Receipt or `POST https://qstate.tensorust.com/api/verify` checks them later; they can also be checked offline with the qstate crate and the public key at https://qstate.tensorust.com/api/key.

## Privacy

See [PRIVACY.md](PRIVACY.md).

## Support

mattbusel@tensorust.com, or open an issue at https://github.com/Mattbusel/dify-plugin-qstate/issues.
