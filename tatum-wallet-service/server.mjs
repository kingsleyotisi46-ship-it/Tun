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
function decryptSecret(value) {
  const raw = Buffer.from(value, "base64");
  if (raw.length < 29) throw new Error("Stored encrypted wallet material is invalid.");
  const key = Buffer.from(ENCRYPTION_KEY, "hex");
  const iv = raw.subarray(0, 12);
  const tag = raw.subarray(12, 28);
  const ciphertext = raw.subarray(28);
  const decipher = createDecipheriv("aes-256-gcm", key, iv);
  decipher.setAuthTag(tag);
  return Buffer.concat([decipher.update(ciphertext), decipher.final()]).toString("utf8");
}
function verifyTatumHmac(body, supplied) {
  if (!WEBHOOK_HMAC_SECRET || !supplied) return false;
  const expected = createHmac("sha512", WEBHOOK_HMAC_SECRET).update(JSON.stringify(body)).digest();
  const actual = Buffer.from(String(supplied), "base64");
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
      signing_ed_ciphertext TEXT,
      signing_ed_pair_id TEXT,
      backup_secp_ciphertext TEXT,
      backup_secp_pair_id TEXT,
      backup_ed_ciphertext TEXT,
      backup_ed_pair_id TEXT,
      signing_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
      backup_confirmed BOOLEAN NOT NULL DEFAULT FALSE,
      bitcoin_address TEXT,
      tron_address TEXT,
      evm_address TEXT,
      wallet_status TEXT NOT NULL DEFAULT 'provisioning',
      last_error TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS signing_ed_ciphertext TEXT;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS signing_ed_pair_id TEXT;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS backup_secp_ciphertext TEXT;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS backup_ed_ciphertext TEXT;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS backup_ed_pair_id TEXT;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS signing_confirmed BOOLEAN NOT NULL DEFAULT FALSE;
    ALTER TABLE tatum_smart_wallets ADD COLUMN IF NOT EXISTS backup_confirmed BOOLEAN NOT NULL DEFAULT FALSE;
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

async function provisionOne(userId, email) {
  const db = await pool.connect();
  let locked = false;
  try {
    await db.query("SELECT pg_advisory_lock(74123, $1)", [userId]);
    locked = true;
    await db.query(
      "INSERT INTO tatum_smart_wallets(user_id,user_email,wallet_status) VALUES($1,$2,'provisioning') ON CONFLICT(user_id) DO UPDATE SET user_email=EXCLUDED.user_email,updated_at=NOW()",
      [userId, email]
    );
    let result = await db.query("SELECT * FROM tatum_smart_wallets WHERE user_id=$1 FOR UPDATE", [userId]);
    let row = result.rows[0];
    if (row.wallet_status === "ready" && row.bitcoin_address && row.tron_address && row.evm_address) {
      return { userId, email, status: "ready", bitcoin: row.bitcoin_address, tron: row.tron_address, evm: row.evm_address };
    }

    const wallets = getSdk();
    let clientApiKey;
    if (row.client_id && row.client_api_key_ciphertext) {
      clientApiKey = decryptSecret(row.client_api_key_ciphertext);
    } else {
      const created = await wallets.custodian.createClient({ body: { isAccountAbstracted: false } });
      if (!created?.id || !created?.clientApiKey) throw new Error("Tatum did not return client credentials.");
      clientApiKey = created.clientApiKey;
      await db.query(
        "UPDATE tatum_smart_wallets SET client_id=$2,client_api_key_ciphertext=$3,updated_at=NOW() WHERE user_id=$1",
        [userId, created.id, encryptSecret(clientApiKey)]
      );
    }

    const client = wallets.initClient({ token: clientApiKey });
    let signingShares;
    if (row.signing_secp_ciphertext && row.signing_secp_pair_id && row.signing_ed_ciphertext && row.signing_ed_pair_id) {
      signingShares = {
        SECP256K1: { share: decryptSecret(row.signing_secp_ciphertext), id: row.signing_secp_pair_id },
        ED25519: { share: decryptSecret(row.signing_ed_ciphertext), id: row.signing_ed_pair_id },
      };
    } else {
      signingShares = await client.generateWallet();
      if (!signingShares?.SECP256K1?.share || !signingShares?.SECP256K1?.id || !signingShares?.ED25519?.share || !signingShares?.ED25519?.id) {
        throw new Error("Tatum did not return signing shares for both supported curves.");
      }
      await db.query(
        "UPDATE tatum_smart_wallets SET signing_secp_ciphertext=$2,signing_secp_pair_id=$3,signing_ed_ciphertext=$4,signing_ed_pair_id=$5,updated_at=NOW() WHERE user_id=$1",
        [userId, encryptSecret(signingShares.SECP256K1.share), signingShares.SECP256K1.id, encryptSecret(signingShares.ED25519.share), signingShares.ED25519.id]
      );
      row.signing_secp_pair_id = signingShares.SECP256K1.id;
      row.signing_ed_pair_id = signingShares.ED25519.id;
    }

    if (!row.signing_confirmed) {
      await client.updateSigningSharePairs({
        body: { signingSharePairIds: [signingShares.SECP256K1.id, signingShares.ED25519.id], status: "STORED_CLIENT" },
      });
      await db.query("UPDATE tatum_smart_wallets SET signing_confirmed=TRUE,updated_at=NOW() WHERE user_id=$1", [userId]);
    }

    result = await db.query("SELECT * FROM tatum_smart_wallets WHERE user_id=$1", [userId]);
    row = result.rows[0];
    let backupShares;
    if (row.backup_secp_ciphertext && row.backup_secp_pair_id && row.backup_ed_ciphertext && row.backup_ed_pair_id) {
      backupShares = {
        SECP256K1: { share: decryptSecret(row.backup_secp_ciphertext), id: row.backup_secp_pair_id },
        ED25519: { share: decryptSecret(row.backup_ed_ciphertext), id: row.backup_ed_pair_id },
      };
    } else {
      backupShares = await client.backupWallet({ body: { generateResponse: JSON.stringify(signingShares) } });
      if (!backupShares?.SECP256K1?.share || !backupShares?.SECP256K1?.id || !backupShares?.ED25519?.share || !backupShares?.ED25519?.id) {
        throw new Error("Tatum did not return backup shares for both curves.");
      }
      await db.query(
        "UPDATE tatum_smart_wallets SET backup_secp_ciphertext=$2,backup_secp_pair_id=$3,backup_ed_ciphertext=$4,backup_ed_pair_id=$5,updated_at=NOW() WHERE user_id=$1",
        [userId, encryptSecret(backupShares.SECP256K1.share), backupShares.SECP256K1.id, encryptSecret(backupShares.ED25519.share), backupShares.ED25519.id]
      );
    }

    result = await db.query("SELECT * FROM tatum_smart_wallets WHERE user_id=$1", [userId]);
    row = result.rows[0];
    if (!row.backup_confirmed) {
      for (const curve of ["SECP256K1", "ED25519"]) {
        await client.storeEncryptedBackupShare({
          path: { backupSharePairId: backupShares[curve].id },
          body: { clientCipherText: encryptSecret(backupShares[curve].share) },
        });
      }
      await client.updateBackupSharePairs({
        body: {
          backupSharePairIds: [backupShares.SECP256K1.id, backupShares.ED25519.id],
          status: "STORED_CLIENT_BACKUP_SHARE",
        },
      });
      await db.query("UPDATE tatum_smart_wallets SET backup_confirmed=TRUE,updated_at=NOW() WHERE user_id=$1", [userId]);
    }

    const details = await client.getClientDetails();
    const namespaces = details?.metadata?.namespaces || {};
    const bitcoin = namespaces.bip122?.address;
    const tron = namespaces.tron?.address;
    const evm = namespaces.eip155?.address;
    if (!bitcoin || !tron || !evm) throw new Error("Tatum did not return Bitcoin, Tron and EVM addresses.");

    await db.query(
      "UPDATE tatum_smart_wallets SET bitcoin_address=$2,tron_address=$3,evm_address=$4,wallet_status='ready',last_error=NULL,updated_at=NOW() WHERE user_id=$1",
      [userId, bitcoin, tron, evm]
    );
    return { userId, email, status: "ready", bitcoin, tron, evm };
  } catch (error) {
    await db.query(
      "UPDATE tatum_smart_wallets SET wallet_status='failed',last_error=$2,updated_at=NOW() WHERE user_id=$1",
      [userId, String(error?.message || "Wallet provisioning failed").slice(0, 500)]
    ).catch(() => {});
    return { userId, email, status: "failed", error: String(error?.message || "Tatum error").slice(0, 240) };
  } finally {
    if (locked) await db.query("SELECT pg_advisory_unlock(74123, $1)", [userId]).catch(() => {});
    db.release();
  }
}

app.get("/health", (_req, res) => res.json({ ok: true, service: "tatum-wallet-service", configured: Boolean(API_KEY && pool && ENCRYPTION_KEY && INTERNAL_TOKEN) }));

app.post("/internal/wallets/provision-verified", requireInternal, async (req, res) => {
  if (!requireStorage(res)) return;
  const requested = Number(req.body?.limit || 3);
  const limit = Math.max(1, Math.min(5, Number.isInteger(requested) ? requested : 3));
  try {
    const users = await pool.query(
      `SELECT u.id, LOWER(u.email) AS email
         FROM banking_customuser u
         LEFT JOIN tatum_smart_wallets w ON w.user_id = u.id
        WHERE u.is_active = TRUE AND u.is_staff = FALSE AND u.is_superuser = FALSE
          AND u.is_verified = TRUE AND u.kyc_status = 'verified'
          AND COALESCE(u.email, '') <> ''
          AND (w.user_id IS NULL OR w.wallet_status <> 'ready')
        ORDER BY u.id ASC
        LIMIT $1`,
      [limit]
    );
    const results = [];
    for (const user of users.rows) results.push(await provisionOne(Number(user.id), user.email));
    const remaining = await pool.query(
      `SELECT COUNT(*)::int AS count FROM banking_customuser u
         LEFT JOIN tatum_smart_wallets w ON w.user_id = u.id
        WHERE u.is_active = TRUE AND u.is_staff = FALSE AND u.is_superuser = FALSE
          AND u.is_verified = TRUE AND u.kyc_status = 'verified'
          AND COALESCE(u.email, '') <> ''
          AND (w.user_id IS NULL OR w.wallet_status <> 'ready')`
    );
    return res.json({ processed: results.length, ready: results.filter(x => x.status === "ready").length, failed: results.filter(x => x.status === "failed").length, remaining: remaining.rows[0].count, results });
  } catch (error) {
    console.error("Verified wallet batch failed:", String(error?.message || error));
    return res.status(500).json({ error: "Could not process verified customer wallets." });
  }
});

app.post("/internal/wallets/:userId/provision", requireInternal, async (req, res) => {
  if (!requireStorage(res)) return;
  const userId = Number(req.params.userId);
  const email = String(req.body?.email || "").trim().toLowerCase();
  if (!Number.isSafeInteger(userId) || userId <= 0 || !email || email.length > 254) {
    return res.status(400).json({ error: "A valid user ID and email are required." });
  }
  const user = await pool.query(
    "SELECT id FROM banking_customuser WHERE id=$1 AND is_active=TRUE AND is_verified=TRUE AND kyc_status='verified' AND is_staff=FALSE AND is_superuser=FALSE",
    [userId]
  );
  if (!user.rowCount) return res.status(403).json({ error: "Only active, verified customer accounts can receive wallets." });
  const result = await provisionOne(userId, email);
  return res.status(result.status === "ready" ? 200 : 502).json(result);
});

app.get("/internal/wallets/:userId", requireInternal, async (req, res) => {
  if (!requireStorage(res)) return;
  const userId = Number(req.params.userId);
  const result = await pool.query(
    "SELECT user_id,bitcoin_address,tron_address,evm_address,wallet_status,created_at FROM tatum_smart_wallets WHERE user_id=$1",
    [userId]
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
  console.error("Request failed:", String(err?.message || "unknown error"));
  res.status(400).json({ error: "Invalid request." });
});

app.listen(PORT, async () => {
  try { await ensureSchema(); console.log(`Tatum wallet service listening on ${PORT}`); }
  catch (error) { console.error("Database schema initialization failed:", String(error?.message || error)); }
});
