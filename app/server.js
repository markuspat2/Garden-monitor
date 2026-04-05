/**
 * Garden Monitor — Local Web Server (Component 3 + 4)
 *
 * Serves the dashboard, streams report updates via SSE,
 * and handles Web Push subscriptions / notifications.
 *
 * Usage:
 *   node server.js
 *
 * Environment variables (all optional):
 *   PORT              — HTTP port (default: 3000)
 *   GARDEN_DIR        — Path to garden data dir (default: C:\garden)
 *   VAPID_PUBLIC_KEY  — VAPID public key  (auto-generated on first run)
 *   VAPID_PRIVATE_KEY — VAPID private key (auto-generated on first run)
 *   VAPID_EMAIL       — Contact email for VAPID (default: admin@localhost)
 *   NOTIFY_EMAIL_TO   — If set, send email alerts via nodemailer
 *   SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS — SMTP config for email
 */

"use strict";

const http = require("http");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------
const PORT = parseInt(process.env.PORT || "3000", 10);
const GARDEN_DIR = process.env.GARDEN_DIR || "C:\\garden";
const REPORT_PATH = path.join(GARDEN_DIR, "report.json");
const IMAGE_PATH = path.join(GARDEN_DIR, "latest.jpg");
const SUBSCRIPTIONS_PATH = path.join(__dirname, "subscriptions.json");
const VAPID_PATH = path.join(__dirname, "vapid-keys.json");

// ---------------------------------------------------------------------------
// VAPID key management
// ---------------------------------------------------------------------------
let webpush;
try {
  webpush = require("web-push");
} catch {
  console.warn("[push] web-push not installed — push notifications disabled.");
  console.warn("[push] Run: npm install");
}

function loadOrGenerateVapidKeys() {
  if (!webpush) return null;

  if (fs.existsSync(VAPID_PATH)) {
    return JSON.parse(fs.readFileSync(VAPID_PATH, "utf8"));
  }

  // Check env vars first
  if (process.env.VAPID_PUBLIC_KEY && process.env.VAPID_PRIVATE_KEY) {
    const keys = {
      publicKey: process.env.VAPID_PUBLIC_KEY,
      privateKey: process.env.VAPID_PRIVATE_KEY,
    };
    fs.writeFileSync(VAPID_PATH, JSON.stringify(keys, null, 2));
    return keys;
  }

  // Auto-generate and persist
  const keys = webpush.generateVAPIDKeys();
  fs.writeFileSync(VAPID_PATH, JSON.stringify(keys, null, 2));
  console.log("[push] Generated new VAPID keys → vapid-keys.json");
  return keys;
}

const vapidKeys = loadOrGenerateVapidKeys();
if (webpush && vapidKeys) {
  webpush.setVapidDetails(
    `mailto:${process.env.VAPID_EMAIL || "admin@localhost"}`,
    vapidKeys.publicKey,
    vapidKeys.privateKey
  );
}

// ---------------------------------------------------------------------------
// Subscription store (simple JSON file)
// ---------------------------------------------------------------------------
function loadSubscriptions() {
  if (!fs.existsSync(SUBSCRIPTIONS_PATH)) return [];
  try {
    return JSON.parse(fs.readFileSync(SUBSCRIPTIONS_PATH, "utf8"));
  } catch {
    return [];
  }
}

function saveSubscriptions(subs) {
  fs.writeFileSync(SUBSCRIPTIONS_PATH, JSON.stringify(subs, null, 2));
}

function addSubscription(sub) {
  const subs = loadSubscriptions();
  const exists = subs.some((s) => s.endpoint === sub.endpoint);
  if (!exists) {
    subs.push(sub);
    saveSubscriptions(subs);
    console.log("[push] New subscription saved. Total:", subs.length);
  }
}

function removeSubscription(endpoint) {
  const subs = loadSubscriptions().filter((s) => s.endpoint !== endpoint);
  saveSubscriptions(subs);
}

// ---------------------------------------------------------------------------
// Send push notifications
// ---------------------------------------------------------------------------
// flags is [{severity, issue, detail}, ...] — extract issue labels for display
function flagLabels(flags) {
  return (flags || []).map((f) => (typeof f === "object" ? f.issue : f));
}

function hasHighSeverityFlag(flags) {
  return (flags || []).some((f) => typeof f === "object" && f.severity === "high");
}

async function sendPushNotifications(report) {
  if (!webpush || !vapidKeys) return;
  if (!report.flags || report.flags.length === 0) return;

  const labels = flagLabels(report.flags);
  const payload = JSON.stringify({
    title: `Garden Alert — ${report.overall_status.toUpperCase()}`,
    body: report.summary || `Flags: ${labels.join(", ")}`,
    flags: labels,
    timestamp: report.timestamp,
  });

  const subs = loadSubscriptions();
  if (subs.length === 0) return;

  console.log(`[push] Sending notifications to ${subs.length} subscriber(s) …`);

  const results = await Promise.allSettled(
    subs.map((sub) =>
      webpush.sendNotification(sub, payload).catch((err) => {
        if (err.statusCode === 410 || err.statusCode === 404) {
          // Subscription expired/invalid — remove it
          removeSubscription(sub.endpoint);
          console.log("[push] Removed expired subscription.");
        }
        throw err;
      })
    )
  );

  const ok = results.filter((r) => r.status === "fulfilled").length;
  const fail = results.filter((r) => r.status === "rejected").length;
  console.log(`[push] Sent: ${ok} ok, ${fail} failed.`);
}

// ---------------------------------------------------------------------------
// Optional email alerts via nodemailer
// ---------------------------------------------------------------------------
async function sendEmailAlert(report) {
  const to = process.env.NOTIFY_EMAIL_TO;
  if (!to) return;

  let nodemailer;
  try {
    nodemailer = require("nodemailer");
  } catch {
    console.warn("[email] nodemailer not installed — email alerts disabled.");
    return;
  }

  const transporter = nodemailer.createTransport({
    host: process.env.SMTP_HOST || "localhost",
    port: parseInt(process.env.SMTP_PORT || "25", 10),
    auth: process.env.SMTP_USER
      ? { user: process.env.SMTP_USER, pass: process.env.SMTP_PASS }
      : undefined,
  });

  await transporter.sendMail({
    from: `"Garden Monitor" <${process.env.SMTP_USER || "garden@localhost"}>`,
    to,
    subject: `Garden Alert — ${report.overall_status.toUpperCase()} [${flagLabels(report.flags).join(", ")}]`,
    text: [
      `Status: ${report.overall_status}`,
      report.summary ? `Summary: ${report.summary}` : "",
      `Flags: ${flagLabels(report.flags).join(", ")}`,
      `Time: ${report.timestamp}`,
      "",
      "Observations:",
      ...(report.observations || []).map((o) => `  • ${o}`),
      "",
      "Flags detail:",
      ...(report.flags || []).map((f) =>
        typeof f === "object"
          ? `  [${f.severity.toUpperCase()}] ${f.issue}: ${f.detail}`
          : `  • ${f}`
      ),
      "",
      "Recommendations:",
      ...(report.recommendations || []).map((r) => `  • ${r}`),
    ].filter((l) => l !== "").join("\n"),
  });

  console.log(`[email] Alert sent to ${to}`);
}

// ---------------------------------------------------------------------------
// SSE (Server-Sent Events) — live report updates
// ---------------------------------------------------------------------------
const sseClients = new Set();

function broadcastReport(report) {
  const data = `data: ${JSON.stringify(report)}\n\n`;
  for (const res of sseClients) {
    try {
      res.write(data);
    } catch {
      sseClients.delete(res);
    }
  }
}

// ---------------------------------------------------------------------------
// File watcher — triggers notifications + SSE on report change
// ---------------------------------------------------------------------------
let lastReportHash = null;
let chokidar;
try {
  chokidar = require("chokidar");
} catch {
  console.warn("[watch] chokidar not installed — falling back to fs.watch.");
}

function watchReport() {
  const onChange = async () => {
    try {
      const raw = fs.readFileSync(REPORT_PATH, "utf8");
      const hash = crypto.createHash("md5").update(raw).digest("hex");
      if (hash === lastReportHash) return;
      lastReportHash = hash;

      const report = JSON.parse(raw);
      console.log(
        `[watch] Report updated — status: ${report.overall_status}, flags: [${flagLabels(report.flags).join(", ")}]`
      );

      // Broadcast to SSE clients
      broadcastReport(report);

      // Push / email only when there are flags or status is not "good"
      if (report.flags && report.flags.length > 0) {
        await sendPushNotifications(report);
        await sendEmailAlert(report);
      }
    } catch (err) {
      console.error("[watch] Error processing report:", err.message);
    }
  };

  if (!fs.existsSync(REPORT_PATH)) {
    console.log(`[watch] Waiting for ${REPORT_PATH} to appear …`);
  }

  if (chokidar) {
    chokidar
      .watch(REPORT_PATH, { ignoreInitial: false, awaitWriteFinish: { stabilityThreshold: 500 } })
      .on("add", onChange)
      .on("change", onChange);
  } else {
    // Fallback: poll every 10 s
    setInterval(() => {
      if (fs.existsSync(REPORT_PATH)) onChange();
    }, 10000);
    if (fs.existsSync(REPORT_PATH)) onChange();
  }
}

// ---------------------------------------------------------------------------
// Static file helpers
// ---------------------------------------------------------------------------
const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js":   "application/javascript; charset=utf-8",
  ".css":  "text/css; charset=utf-8",
  ".json": "application/json",
  ".jpg":  "image/jpeg",
  ".jpeg": "image/jpeg",
  ".png":  "image/png",
  ".ico":  "image/x-icon",
};

function serveFile(res, filePath) {
  if (!fs.existsSync(filePath)) {
    res.writeHead(404);
    res.end("Not found");
    return;
  }
  const ext = path.extname(filePath).toLowerCase();
  const ct = MIME_TYPES[ext] || "application/octet-stream";
  res.writeHead(200, { "Content-Type": ct });
  fs.createReadStream(filePath).pipe(res);
}

function jsonResponse(res, status, obj) {
  res.writeHead(status, { "Content-Type": "application/json" });
  res.end(JSON.stringify(obj));
}

// ---------------------------------------------------------------------------
// Request router
// ---------------------------------------------------------------------------
async function handleRequest(req, res) {
  const url = new URL(req.url, `http://localhost`);
  const pathname = url.pathname;

  // CORS for local dev
  res.setHeader("Access-Control-Allow-Origin", "*");

  // ── GET /api/report ──────────────────────────────────────────────────────
  if (pathname === "/api/report" && req.method === "GET") {
    if (!fs.existsSync(REPORT_PATH)) {
      return jsonResponse(res, 404, { error: "No report yet. Run the analysis task first." });
    }
    try {
      const report = JSON.parse(fs.readFileSync(REPORT_PATH, "utf8"));
      return jsonResponse(res, 200, report);
    } catch {
      return jsonResponse(res, 500, { error: "Failed to parse report.json" });
    }
  }

  // ── GET /api/image ───────────────────────────────────────────────────────
  if (pathname === "/api/image" && req.method === "GET") {
    if (!fs.existsSync(IMAGE_PATH)) {
      res.writeHead(404);
      return res.end("No image yet.");
    }
    res.writeHead(200, {
      "Content-Type": "image/jpeg",
      "Cache-Control": "no-cache, no-store, must-revalidate",
    });
    return fs.createReadStream(IMAGE_PATH).pipe(res);
  }

  // ── GET /api/vapid-public-key ────────────────────────────────────────────
  if (pathname === "/api/vapid-public-key" && req.method === "GET") {
    if (!vapidKeys) {
      return jsonResponse(res, 503, { error: "Push notifications not available." });
    }
    return jsonResponse(res, 200, { key: vapidKeys.publicKey });
  }

  // ── POST /api/subscribe ──────────────────────────────────────────────────
  if (pathname === "/api/subscribe" && req.method === "POST") {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      try {
        const sub = JSON.parse(body);
        addSubscription(sub);
        return jsonResponse(res, 201, { ok: true });
      } catch {
        return jsonResponse(res, 400, { error: "Invalid subscription payload" });
      }
    });
    return;
  }

  // ── POST /api/unsubscribe ────────────────────────────────────────────────
  if (pathname === "/api/unsubscribe" && req.method === "POST") {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      try {
        const { endpoint } = JSON.parse(body);
        removeSubscription(endpoint);
        return jsonResponse(res, 200, { ok: true });
      } catch {
        return jsonResponse(res, 400, { error: "Invalid payload" });
      }
    });
    return;
  }

  // ── GET /api/events (SSE) ────────────────────────────────────────────────
  if (pathname === "/api/events" && req.method === "GET") {
    res.writeHead(200, {
      "Content-Type": "text/event-stream",
      "Cache-Control": "no-cache",
      Connection: "keep-alive",
    });
    res.write("retry: 3000\n\n"); // reconnect after 3 s
    sseClients.add(res);

    // Send current report immediately on connect
    if (fs.existsSync(REPORT_PATH)) {
      try {
        const report = JSON.parse(fs.readFileSync(REPORT_PATH, "utf8"));
        res.write(`data: ${JSON.stringify(report)}\n\n`);
      } catch {/* ignore */}
    }

    req.on("close", () => sseClients.delete(res));
    return;
  }

  // ── GET /sw.js ───────────────────────────────────────────────────────────
  if (pathname === "/sw.js") {
    return serveFile(res, path.join(__dirname, "public", "sw.js"));
  }

  // ── Static files ─────────────────────────────────────────────────────────
  if (pathname === "/" || pathname === "/index.html") {
    return serveFile(res, path.join(__dirname, "public", "index.html"));
  }

  const staticPath = path.join(__dirname, "public", pathname.replace(/^\//, ""));
  if (fs.existsSync(staticPath) && fs.statSync(staticPath).isFile()) {
    return serveFile(res, staticPath);
  }

  res.writeHead(404);
  res.end("Not found");
}

// ---------------------------------------------------------------------------
// Start server
// ---------------------------------------------------------------------------
const server = http.createServer((req, res) => {
  handleRequest(req, res).catch((err) => {
    console.error("[server] Unhandled error:", err);
    if (!res.headersSent) {
      res.writeHead(500);
      res.end("Internal server error");
    }
  });
});

server.listen(PORT, "0.0.0.0", () => {
  console.log("==============================================");
  console.log(` Garden Monitor — Web App`);
  console.log(`  Local:   http://localhost:${PORT}`);
  console.log(`  Network: http://<your-ip>:${PORT}`);
  console.log(`  Garden:  ${GARDEN_DIR}`);
  if (vapidKeys) {
    console.log(`  Push:    enabled (VAPID configured)`);
  }
  console.log("==============================================");
  watchReport();
});

server.on("error", (err) => {
  if (err.code === "EADDRINUSE") {
    console.error(`[server] Port ${PORT} is already in use. Set PORT env var to use a different port.`);
  } else {
    console.error("[server] Server error:", err);
  }
  process.exit(1);
});
