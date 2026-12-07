# Privacy policy

This plugin is published by Tensorust LLC (https://tensorust.com).

## What the plugin sends

All requests go to one host, `https://qstate.tensorust.com`.

- **Swap Quote:** the chain, the tokens, the amount, the taker wallet address and the optional destination chain, recipient, slippage and source.
- **Swap Receipt:** the chain, the transaction hash (or Solana signature or CoW order uid) and the optional quote id.
- **Verify Receipt:** the receipt and, for a batch, the item (hash, index, inclusion proof) you paste in.

The plugin sends no conversation history, user identifiers or files, and it calls no other host. It holds no wallet or key and signs nothing.

## What the plugin stores

The plugin stores nothing and has no settings. It keeps no logs, files or caches.

## What Tensorust does with the data

Wallet addresses in a quote are screened against the OFAC SDN list. The quote is requested from the aggregator named in it (0x, KyberSwap, Velora, CoW, Jupiter, Relay, LI.FI, deBridge or THORChain), which receives the route and the taker address. Tensorust keeps the quote id and its parameters so an executed swap can be matched to its quote for a receipt. Receipts are signed over data read from the public blockchain. Verification requests are not kept. The hosting provider (Vercel) keeps standard server logs (time, path, IP address and client type). Nothing is sold, shared for ads or used to build profiles.

## Contact

mattbusel@tensorust.com
