"""PWA pieces: web-app manifest, service worker, offline page and a health check."""
from django.contrib.staticfiles.storage import staticfiles_storage
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.translation import get_language, gettext as _

SW_VERSION = "ahbs-brand-v4"


def manifest(request):
    icon = lambda f: staticfiles_storage.url(f"icons/{f}")
    data = {
        "name": "Anand Hall Booking System", "short_name": "AHBS", "description": _("Hall bookings, payments and receipts"),
        "id": "/", "start_url": "/", "scope": "/", "display": "standalone", "orientation": "portrait",
        "lang": get_language() or "gu", "background_color": "#f4f1e8", "theme_color": "#f4f1e8",
        "icons": [
            {"src": icon("icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": icon("icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": icon("icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
        "shortcuts": [
            {"name": _("New booking"), "url": "/bookings/new/", "icons": [{"src": icon("icon-192.png"), "sizes": "192x192"}]},
            {"name": _("Calendar"), "url": "/calendar/", "icons": [{"src": icon("icon-192.png"), "sizes": "192x192"}]},
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


SW_JS = """/* Hall Booking service worker (%(v)s).
   - Pages are ALWAYS fetched from the server (never cached): bookings and money data stay private and fresh.
   - Static files, fonts and the CDN scripts (Tailwind / Alpine / Chart.js) are cached so the app opens fast.
   - If the server cannot be reached, a friendly offline page is shown. */
const CACHE = "%(v)s";
const OFFLINE = "/offline/";
const CDN = ["cdn.tailwindcss.com", "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "fonts.googleapis.com", "fonts.gstatic.com"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll([OFFLINE])).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET") return;
  if (req.mode === "navigate") {                                   // page: network only, offline page as fallback
    e.respondWith(fetch(req).catch(() => caches.match(OFFLINE)));
    return;
  }
  const isStatic = url.origin === location.origin && url.pathname.startsWith("/static/");
  if (isStatic || CDN.includes(url.hostname)) {                    // stale-while-revalidate
    e.respondWith(caches.open(CACHE).then(async (cache) => {
      const hit = await cache.match(req);
      const net = fetch(req).then((res) => { if (res && (res.ok || res.type === "opaque")) cache.put(req, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    }));
  }
});
"""


def service_worker(request):
    resp = HttpResponse(SW_JS % {"v": SW_VERSION}, content_type="application/javascript")
    resp["Cache-Control"] = "no-cache"          # browsers must re-check the worker file
    return resp


def offline(request):
    return render(request, "offline.html")


def healthz(request):
    """For load balancers / uptime monitors: 200 when the database answers."""
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        return JsonResponse({"status": "ok"})
    except Exception:
        return JsonResponse({"status": "error"}, status=503)
