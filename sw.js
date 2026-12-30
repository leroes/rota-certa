const APP_VERSION = '2.0.0';
const STATIC_CACHE = `rota-certa-static-v${APP_VERSION}`;
const DATA_CACHE = `rota-certa-data-v${APP_VERSION}`;

const CORE_ASSETS = [
  './index.html',
  './manifest.webmanifest',
  './icon.svg'
];

const OPTIONAL_STATIC_ASSETS = [
  './icon-192.png',
  './icon-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const staticCache = await caches.open(STATIC_CACHE);
      await staticCache.addAll(CORE_ASSETS);

      // Pré-cache opcional dos PNGs (evita falha se ainda não foram gerados)
      await Promise.all(
        OPTIONAL_STATIC_ASSETS.map(async (asset) => {
          try {
            const res = await fetch(asset, { cache: 'no-cache' });
            if (res.ok) await staticCache.put(asset, res);
          } catch (_) {}
        })
      );

      // Pré-cache opcional do banco de produção
      try {
        const res = await fetch('./banco_prod.json', { cache: 'no-cache' });
        if (res.ok) {
          const dataCache = await caches.open(DATA_CACHE);
          await dataCache.put('./banco_prod.json', res);
        }
      } catch (_) {}
    })()
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(
        keys
          .filter((key) => key.startsWith('rota-certa-') && key !== STATIC_CACHE && key !== DATA_CACHE)
          .map((key) => caches.delete(key))
      );
      await self.clients.claim();
    })()
  );
});

self.addEventListener('message', (event) => {
  if (event.data === 'SKIP_WAITING' || event.data?.type === 'SKIP_WAITING') {
    self.skipWaiting();
  }
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (!url.protocol.startsWith('http')) return;

  // Fontes do Google: cacheia após o primeiro carregamento
  if (url.hostname === 'fonts.googleapis.com' || url.hostname === 'fonts.gstatic.com') {
    event.respondWith(staleWhileRevalidate(request, STATIC_CACHE));
    return;
  }

  // Não intercepta APIs externas (ex.: Gemini API)
  if (url.origin !== self.location.origin) return;

  // Banco de questões: Network-First para refletir novos lotes online
  if (url.pathname.endsWith('/banco_prod.json')) {
    event.respondWith(networkFirstBanco(request));
    return;
  }

  // Navegação HTML: Network-First com fallback para index.html salvo
  if (request.mode === 'navigate') {
    event.respondWith(networkFirstPage(request));
    return;
  }

  // Demais arquivos locais (ícones, manifest, etc.)
  event.respondWith(staleWhileRevalidate(request, STATIC_CACHE));
});

async function networkFirstBanco(request) {
  const cache = await caches.open(DATA_CACHE);
  try {
    const response = await fetch(request.url, { cache: 'no-cache' });
    if (response.ok) {
      cache.put(request, response.clone());
      return response;
    }
    throw new Error(`HTTP ${response.status}`);
  } catch (_) {
    const cached = await cache.match(request);
    if (cached) return cached;
    return new Response(JSON.stringify({ error: 'offline' }), {
      status: 503,
      headers: { 'Content-Type': 'application/json; charset=utf-8' }
    });
  }
}

async function networkFirstPage(request) {
  const cache = await caches.open(STATIC_CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) {
      cache.put('./index.html', response.clone());
    }
    return response;
  } catch (_) {
    return (await cache.match(request)) || (await cache.match('./index.html'));
  }
}

async function staleWhileRevalidate(request, cacheName) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);

  const networkPromise = fetch(request)
    .then((response) => {
      if (response.ok) {
        cache.put(request, response.clone());
      }
      return response;
    })
    .catch(() => null);

  return cached || (await networkPromise) || new Response('', { status: 504 });
}