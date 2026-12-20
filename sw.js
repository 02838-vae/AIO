/* Service worker cho trang AIO: ảnh cache-first, index/manifest network-first (timeout) */
const PAGE = "aio-page-v1";
const IMG = "aio-img-v1";
const IMG_RE = /\/(pn_thumb|pn_img|ac_img|category_img|emr_img)\/|\/room\.webp$/;
const MAX_IMG = 800;

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) =>
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== PAGE && k !== IMG) await caches.delete(k);
    await self.clients.claim();
  })())
);

async function cacheFirst(req, name) {
  const c = await caches.open(name);
  const hit = await c.match(req);
  if (hit) return hit;
  const res = await fetch(req);
  if (res.ok) {
    c.put(req, res.clone());
    if (name === IMG) trim(c);
  }
  return res;
}

async function trim(c) {
  const keys = await c.keys();
  if (keys.length > MAX_IMG) for (const k of keys.slice(0, keys.length - MAX_IMG)) await c.delete(k);
}

async function netFirst(req, ms) {
  const c = await caches.open(PAGE);
  try {
    const res = await Promise.race([fetch(req), new Promise((_, rej) => setTimeout(rej, ms))]);
    if (res.ok) c.put(req, res.clone());
    return res;
  } catch (_) {
    const hit = await c.match(req);
    return hit || fetch(req);
  }
}

self.addEventListener("fetch", (e) => {
  const r = e.request;
  if (r.method !== "GET") return;
  const u = new URL(r.url);
  if (u.origin !== location.origin) return;
  if (IMG_RE.test(u.pathname)) return e.respondWith(cacheFirst(r, IMG));
  if (/\/partno\/catalog\.js$/.test(u.pathname) && u.search) return e.respondWith(cacheFirst(r, PAGE)); // có ?v=
  if (r.mode === "navigate" || /\/img_manifest\.json$/.test(u.pathname)) return e.respondWith(netFirst(r, 2500));
});
