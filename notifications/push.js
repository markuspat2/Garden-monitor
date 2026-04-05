/**
 * Garden Monitor — Push Notification Utility (Component 4)
 *
 * Standalone script to manually trigger push notifications.
 * Useful for testing without waiting for the analysis cycle.
 *
 * Usage:
 *   node push.js                         # send alert from current report.json
 *   node push.js --test                  # send a test notification to all subscribers
 *   node push.js --report C:\garden\report.json
 *
 * This script shares the same subscriptions.json and vapid-keys.json
 * as the main server (../app/).
 */

"use strict";

const fs   = require("fs");
const path = require("path");

const APP_DIR          = path.join(__dirname, "..", "app");
const VAPID_PATH       = path.join(APP_DIR, "vapid-keys.json");
const SUBSCRIPTIONS    = path.join(APP_DIR, "subscriptions.json");
const DEFAULT_REPORT   = process.env.GARDEN_DIR
  ? path.join(process.env.GARDEN_DIR, "report.json")
  : "C:\\garden\\report.json";

// ── Parse args ───────────────────────────────────────────────────────────────
const args   = process.argv.slice(2);
const isTest = args.includes("--test");
const reportFlagIdx = args.indexOf("--report");
const reportPath = reportFlagIdx !== -1 ? args[reportFlagIdx + 1] : DEFAULT_REPORT;

// ── Load dependencies ────────────────────────────────────────────────────────
let webpush;
try {
  webpush = require("web-push");
} catch {
  console.error("web-push is not installed. Run: cd app && npm install");
  process.exit(1);
}

// ── Load VAPID keys ──────────────────────────────────────────────────────────
if (!fs.existsSync(VAPID_PATH)) {
  console.error(`VAPID keys not found at ${VAPID_PATH}`);
  console.error("Start the web server once to auto-generate them.");
  process.exit(1);
}
const { publicKey, privateKey } = JSON.parse(fs.readFileSync(VAPID_PATH, "utf8"));
webpush.setVapidDetails("mailto:admin@localhost", publicKey, privateKey);

// ── Load subscriptions ───────────────────────────────────────────────────────
if (!fs.existsSync(SUBSCRIPTIONS)) {
  console.log("No subscriptions found. Open the dashboard and enable push alerts first.");
  process.exit(0);
}
const subs = JSON.parse(fs.readFileSync(SUBSCRIPTIONS, "utf8"));
if (subs.length === 0) {
  console.log("No active subscriptions.");
  process.exit(0);
}
console.log(`Found ${subs.length} subscriber(s).`);

// ── Build payload ────────────────────────────────────────────────────────────
let payload;

if (isTest) {
  payload = JSON.stringify({
    title: "Garden Monitor — Test",
    body:  "Push notifications are working correctly.",
    flags: [],
  });
  console.log("Sending TEST notification…");
} else {
  if (!fs.existsSync(reportPath)) {
    console.error(`Report not found: ${reportPath}`);
    console.error("Run the analysis task first, or use --test for a test notification.");
    process.exit(1);
  }

  let report;
  try {
    report = JSON.parse(fs.readFileSync(reportPath, "utf8"));
  } catch (err) {
    console.error("Failed to parse report.json:", err.message);
    process.exit(1);
  }

  if (!report.flags || report.flags.length === 0) {
    console.log("Report has no flags — no notification sent. Use --test to force one.");
    process.exit(0);
  }

  // flags may be objects {severity, issue, detail} or plain strings
  const flagLabels = report.flags.map((f) => (typeof f === "object" ? f.issue : f));

  payload = JSON.stringify({
    title: `Garden Alert — ${(report.overall_status || "unknown").toUpperCase()}`,
    body:  report.summary || `Flags: ${flagLabels.join(", ")}`,
    flags: flagLabels,
    timestamp: report.timestamp,
  });
  console.log(`Sending alert for flags: ${flagLabels.join(", ")}`);
}

// ── Send ─────────────────────────────────────────────────────────────────────
(async () => {
  const results = await Promise.allSettled(
    subs.map((sub) => webpush.sendNotification(sub, payload))
  );

  let ok = 0, fail = 0;
  results.forEach((r, i) => {
    if (r.status === "fulfilled") {
      ok++;
    } else {
      fail++;
      console.error(`  Subscriber ${i + 1} failed:`, r.reason?.message || r.reason);
    }
  });

  console.log(`Done — ${ok} sent, ${fail} failed.`);
  process.exit(fail > 0 ? 1 : 0);
})();
