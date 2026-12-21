import express from "express";
import pg from "pg";
import { createCipheriv, createDecipheriv, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { TatumWalletsSdk } from "@tatumio/wallet-sdk";

const app = express();
app.disable("x-powered-by");
app.use(express.json({ limit: "256kb" }));

const PORT = Number(process.env.PORT || 10000);
const API_KEY = process.env.TATUM_TESTNET_API_KEY || "";
const DATABASE_URL = process.env.DATABASE_URL || "";
const ENCRYPTION_KEY = process.env.WALLET_ENCRYPTION_KEY || "";
const INTERNAL_TOKEN = process.env.INTERNAL_API_TOKEN || "";
const WEBHOOK_HMAC_SECRET = process.env.TATUM_WEBHOOK_HMAC_SECRET || "";
const pool = DATABASE_URL ? new pg.Pool({
  connectionString: DATABASE_URL,
  ssl: process.env.PGSSLMODE === "disable" ? false : { rejectUnauthorized: false },
  max: 5,
}) : null;

let sdk;
function getSdk() {
  if (!API_KEY) throw new Error("TATUM_TESTNET_API_KEY is not configured.");
  return sdk ??= new TatumWalletsSdk({ apiKey: API_KEY });
}
function requireInternal(req, res, next) {
  if (!INTERNAL_TOKEN || req.get("x-internal-token") !== INTERNAL_TOKEN) {
    return res.status(401).json({ error: "Unauthorized" });
  }
  next();
}
function requireStorage(res) {
  if (!pool) { res.status(503).json({ error: "DATABASE_URL is not configured." }); return false; }
  if (!ENCRYPTION_KEY || !/^[a-f0-9]{64}$/i.test(ENCRYPTION_KEY)) {
    res.status(503).json({ error: "WALLET_ENCRYPTION_KEY must be a 32-byte hex key." }); return false;
  }
  return true;
}
function encryptSecret(value) {
  const key = Buffer.from(ENCRYPTION_KEY, "hex");
  const iv = randomBytes(12);
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const ciphertext = Buffer.concat([cipher.update(value, "utf8"), cipher.final()]);
  return Buffer.concat([iv, cipher.getAuthTag(), ciphertext]).toString("base64");
}
function verifyTatumHmac(body, supplied) {
  if (!WEBHOOK_HMAC_SECRET || !supplied) return false;
  const expected = createHmac("sha512", WEBHOOK_HMAC_SECRET).update(JSON.stringify(body)).digest();
  let actual;
  try { actual = Buffer.from(supplied, "base64"); } catch { return false; }
  return actual.length === expected.length && timingSafeEqual(actual, expected);
}
async function ensureSchema() {
  if (!pool) return;
  await pool.query(`
    CREATE TABLE IF NOT EXISTS tatum_smart_wallets (
      user_id BIGINT PRIMARY KEY,
      user_email TEXT NOT NULL,
      client_id TEXT,
      client_api_key_ciphertext TEXT,
      signing_secp_ciphertext TEXT,
      signing_secp_pair_id TEXT,
      backup_secp_pair_id TEXT,
      bitcoin_address TEXT,
      tron_address TEXT,
      evm_address TEXT,
      wallet_status TEXT NOT NULL DEFAULT 'provisioning',
      last_error TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE UNIQUE INDEX IF NOT EXISTS tatum_wallet_btc_address_uq
      ON tatum_smart_wallets (LOWER(bitcoin_address)) WHERE bitcoin_address IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS tatum_wallet_tron_address_uq
      ON tatum_smart_wallets (LOWER(tron_address)) WHERE tron_address IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS tatum_wallet_evm_address_uq
      ON tatum_smart_wallets (LOWER(evm_address)) WHERE evm_address IS NOT NULL;
    CREATE TABLE IF NOT EXISTS tatum_webhook_events (
      id BIGSERIAL PRIMARY KEY,
      chain TEXT NOT NULL,
      tx_id TEXT NOT NULL,
      payload JSONB NOT NULL,
      processing_status TEXT NOT NULL DEFAULT 'received',
      received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      UNIQUE(chain, tx_id)
    );
  `);
}
app.get("/health", (_req, res) => res.json({ ok: true, service: "tatum-wallet-service", configured: Boolean(API_KEY && pool && ENCRYPTION_KEY && INTERNAL_TOKEN) }));

app.post("/internal/wallets/:userId/provision", requireInternal, async (req, res) => {
  if (!requireStorage(res)) return;
  const userId = Number(req.params.userId);
  const email = String(req.body?.email || "").trim().toLowerCase();
  if (!Number.isSafeInteger(userId) || userId <= 0 || !email || email.length > 254) {
    return res.status(400).json({ error: "A valid user ID and email are required." });
  }
  const db = await pool.connect();
  let createdClient;
  try {
    await db.query("BEGIN");
    const existing = await db.query("SELECT * FROM tatum_smart_wallets WHERE user_id=$1 FOR UPDATE", [userId]);
    if (existing.rowCount && existing.rows[0].wallet_status === "ready") {
      await db.query("COMMIT");
      const w = existing.rows[0];
      return res.json({ status: "ready", bitcoin: w.bitcoin_address, tron: w.tron_address, evm: w.evm_address });
    }
    if (existing.rowCount && existing.rows[0].wallet_status === "provisioning") {
      await db.query("UPDATE tatum_smart_wallets SET wallet_status='retrying', updated_at=NOW() WHERE user_id=$1", [userId]);
    } else {
      await db.query(
        "INSERT INTO tatum_smart_wallets(user_id,user_email,wallet_status) VALUES($1,$2,'provisioning') ON CONFLICT(user_id) DO UPDATE SET user_email=EXCLUDED.user_email,wallet_status='provisioning',last_error=NULL,updated_at=NOW()",
        [userId, email]
      );
    }
    await db.query("COMMIT");

    const wallets = getSdk();
    createdClient = await wallets.custodian.createClient({ body: { isAccountAbstracted: false } });
    if (!createdClient?.id || !createdClient?.clientApiKey) throw new Error("Tatum did not return client credentials.");
    const client = wallets.initClient({ token: createdClient.clientApiKey });
    const shares = await client.generateWallet();
    if (!shares?.SECP256K1?.share || !shares?.SECP256K1?.id || !shares?.ED25519?.share || !shares?.ED25519?.id) throw new Error("Tatum did not return both signing shares.");

    // Persist signing material encrypted before confirming it with Tatum.
    await pool.query(
      "UPDATE tatum_smart_wallets SET client_id=$2,client_api_key_ciphertext=$3,signing_secp_ciphertext=$4,signing_secp_pair_id=$5,updated_at=NOW() WHERE user_id=$1",
      [userId, createdClient.id, encryptSecret(createdClient.clientApiKey), encryptSecret(shares.SECP256K1.share), shares.SECP256K1.id]
    );

    // Create a recovery share immediately and let Tatum hold its encrypted copy.
    const backup = await client.backupWallet({ body: { generateResponse: JSON.stringify(shares) } });
    if (!backup?.SECP256K1?.share || !backup?.SECP256K1?.id) throw new Error("Tatum backup share generation failed.");
    await client.storeEncryptedBackupShare({
      path: { backupSharePairId: backup.SECP256K1.id },
      body: { clientCipherText: encryptSecret(backup.SECP256K1.share) },
    });
    await client.updateBackupSharePairs({
      body: { backupSharePairIds: [backup.SECP256K1.id], status: "STORED_CLIENT_BACKUP_SHARE" },
    });
    await pool.query("UPDATE tatum_smart_wallets SET backup_secp_pair_id=$2,updated_at=NOW() WHERE user_id=$1", [userId, backup.SECP256K1.id]);

    await client.updateSigningSharePairs({
      body: { signingSharePairIds: [shares.SECP256K1.id], status: "STORED_CLIENT" },
    });
    const details = await client.getClientDetails();
    const namespaces = details?.metadata?.namespaces || {};
    const bitcoin = namespaces.bip122?.address;
    const tron = namespaces.tron?.address;
    const evm = namespaces.eip155?.address;
    if (!bitcoin || !tron || !evm) throw new Error("Tatum wallet addresses were incomplete.");

    await pool.query(
      "UPDATE tatum_smart_wallets SET bitcoin_address=$2,tron_address=$3,evm_address=$4,wallet_status='ready',last_error=NULL,updated_at=NOW() WHERE user_id=$1",
      [userId, bitcoin, tron, evm]
    );
    return res.status(201).json({ status: "ready", bitcoin, tron, evm, networks: ["BTC", "USDT-TRC20", "USDT-ERC20", "USDT-BEP20"] });
  } catch (error) {
    await pool.query(
      "UPDATE tatum_smart_wallets SET wallet_status='failed',last_error=$2,updated_at=NOW() WHERE user_id=$1",
      [userId, String(error?.message || "Wallet provisioning failed").slice(0, 500)]
    ).catch(() => {});
    return res.status(502).json({ error: "Wallet provisioning failed. No deposit address was issued.", detail: String(error?.message || "Tatum error").slice(0, 300) });
  } finally {
    db.release();
  }
});

app.get("/internal/wallets/:userId", requireInternal, async (req, res) => {
  if (!requireStorage(res)) return;
  const result = await pool.query(
    "SELECT user_id,bitcoin_address,tron_address,evm_address,wallet_status,created_at FROM tatum_smart_wallets WHERE user_id=$1",
    [Number(req.params.userId)]
  );
  if (!result.rowCount) return res.status(404).json({ error: "Wallet not found." });
  return res.json(result.rows[0]);
});

app.post("/webhooks/tatum", async (req, res) => {
  if (!pool) return res.status(503).json({ error: "Webhook storage unavailable." });
  if (!verifyTatumHmac(req.body?.event?.body || req.body?.data || req.body, req.get("x-payload-hash"))) return res.status(401).json({ error: "Invalid webhook signature." });
  const payload = req.body?.data || req.body;
  const chain = String(payload?.chain || "");
  const txId = String(payload?.txId || payload?.transactionHash || "");
  if (!chain || !txId || txId.length > 200) return res.status(400).json({ error: "Incomplete event." });
  try {
    await pool.query(
      "INSERT INTO tatum_webhook_events(chain,tx_id,payload) VALUES($1,$2,$3::jsonb) ON CONFLICT(chain,tx_id) DO NOTHING",
      [chain, txId, JSON.stringify(payload)]
    );
    return res.status(200).json({ accepted: true });
  } catch {
    return res.status(500).json({ error: "Could not persist webhook event." });
  }
});

app.use((err, _req, res, _next) => {
  // Do not log request bodies, API keys, or wallet share material.
  console.error("Request failed:", String(err?.message || "unknown error"));
  res.status(400).json({ error: "Invalid request." });
});

app.listen(PORT, async () => {
  try { await ensureSchema(); console.log(`Tatum wallet service listening on ${PORT}`); }
  catch (error) { console.error("Database schema initialization failed:", String(error?.message || error)); }
});
