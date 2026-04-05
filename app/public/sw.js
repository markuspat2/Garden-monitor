/**
 * Garden Monitor — Service Worker (Component 4)
 * Handles Web Push notifications.
 */

"use strict";

const CACHE_NAME = "garden-monitor-v1";
const STATIC_ASSETS = ["/", "/index.html"];

// ── Install ──────────────────────────────────────────────────────────────────
self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS))
  );
  self.skipWaiting();
});

// ── Activate ─────────────────────────────────────────────────────────────────
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// ── Fetch (cache-first for static assets) ────────────────────────────────────
self.addEventListener("fetch", (event) => {
  // Don't intercept API calls or SSE — always go to network
  if (event.request.url.includes("/api/")) return;

  event.respondWith(
    caches.match(event.request).then((cached) => cached || fetch(event.request))
  );
});

// ── Push notification received ────────────────────────────────────────────────
self.addEventListener("push", (event) => {
  let data = { title: "Garden Alert", body: "Check your garden.", flags: [] };

  if (event.data) {
    try {
      data = event.data.json();
    } catch {
      data.body = event.data.text();
    }
  }

  const statusEmoji = {
    healthy: "✅",
    watch: "👀",
    warning: "⚠️",
    critical: "🚨",
  };

  // Determine badge colour from flags
  const hasCritical = ["wilting", "mold", "pest_damage"].some((f) =>
    (data.flags || []).includes(f)
  );
  const icon = hasCritical ? "/icon-critical.png" : "/icon-warning.png";

  event.waitUntil(
    self.registration.showNotification(data.title || "Garden Monitor", {
      body: data.body || `Flags: ${(data.flags || []).join(", ")}`,
      icon,
      badge: "/icon-badge.png",
      tag: "garden-alert",          // replaces previous notification
      renotify: true,
      data: { url: "/" },
      actions: [
        { action: "view", title: "View Dashboard" },
        { action: "dismiss", title: "Dismiss" },
      ],
    })
  );
});

// ── Notification click ────────────────────────────────────────────────────────
self.addEventListener("notificationclick", (event) => {
  event.notification.close();

  if (event.action === "dismiss") return;

  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      // Focus existing window if open
      for (const client of clientList) {
        if (client.url.includes(self.location.origin) && "focus" in client) {
          return client.focus();
        }
      }
      // Otherwise open new window
      if (clients.openWindow) {
        return clients.openWindow(event.notification.data?.url || "/");
      }
    })
  );
});
