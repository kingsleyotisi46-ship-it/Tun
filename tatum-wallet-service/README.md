# Tatum Smart Wallet service

Separate Node.js service for Tatum Smart Wallets. It is intentionally separate from Django because Tatum's Wallet SDK is ESM/Node based.

## Required Render environment variables

- `TATUM_TESTNET_API_KEY`: testnet key only during staging.
- `DATABASE_URL`: same Neon PostgreSQL connection string used by the Django service. This service creates two isolated `tatum_*` tables.
- `WALLET_ENCRYPTION_KEY`: 64-character random hex string (32 bytes). Keep it only in Render secrets; never commit it.
- `INTERNAL_API_TOKEN`: long random secret shared only with the Django backend.
- `TATUM_WEBHOOK_HMAC_SECRET`: random HMAC secret enabled against the same Tatum testnet key.

## Routes

- `GET /health`: service health/configuration indicator.
- `POST /internal/wallets/:userId/provision`: protected by `x-internal-token`; creates one Tatum client per user, generates a Smart Wallet, encrypts the SECP256K1 signing share, creates and stores a recovery share, confirms share storage, and returns BTC, Tron, and EVM addresses.
- `GET /internal/wallets/:userId`: protected address lookup.
- `POST /webhooks/tatum`: verifies Tatum's `x-payload-hash` HMAC-SHA512 signature and stores events idempotently.

## Important staging limitations

This first service stage stores authenticated webhook events as pending records; it does **not** credit customer balances. Before enabling deposits, the Django integration must validate the exact chain, USDT contract, transfer recipient, token amount/decimals, transaction receipt and finality, then post an idempotent ledger credit. Never use the event's display symbol alone to decide that a payment is USDT.

Tatum Smart Wallets provide one EVM address shared by Ethereum and BNB Smart Chain, plus separate Tron and Bitcoin addresses. The service provisions testnet wallets only. Do not use these addresses for mainnet deposits.
