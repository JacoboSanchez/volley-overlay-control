import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

const analyze = process.env.ANALYZE === 'true';

// Pre-compresses static assets at build time. The FastAPI app serves
// uncompressed bundles and lets ``GZipMiddleware`` gzip on the fly,
// so the ``.gz`` / ``.br`` siblings only add value when a reverse
// proxy (nginx with ``gzip_static``/``brotli_static``, Caddy, or a
// CDN) is in front and can serve them directly without recompressing.
// ``vite-plugin-compression2`` is a soft dep: when it isn't installed
// the build still succeeds, it just skips emitting the siblings.
async function maybeCompression() {
  try {
    const mod = await import('vite-plugin-compression2');
    const compression = mod.compression || mod.default;
    return [
      compression({ algorithm: 'gzip', algorithms: ['gzip'], threshold: 1024 }),
      compression({ algorithm: 'brotliCompress', algorithms: ['brotliCompress'], threshold: 1024 }),
    ];
  } catch {
    return [];
  }
}

// The backend serves /manifest.webmanifest itself (APP_TITLE rename,
// per-board start_url variants, and — for a signed-in owner — their
// overlays as app `shortcuts`, personalised via the vsession cookie; see
// app/bootstrap.py). vite-plugin-pwa unconditionally adds the static
// build-time manifest to the service worker precache, and the SW answers
// bare /manifest.webmanifest fetches from that cache — so a PWA installed
// from the main screen froze the anonymous build-time manifest (no
// shortcuts, default title). Board installs only escaped because their
// ?oid= query string defeats the precache's exact-URL match. Strip the
// manifest from the precache so every manifest fetch reaches the backend:
// the manifest is install metadata the browser re-reads over the network,
// never something the installed app needs offline.
function serveManifestFromNetwork() {
  let pwaApi;
  return {
    name: 'serve-manifest-from-network',
    apply: 'build',
    configResolved(config) {
      pwaApi = config.plugins.find((p) => p.name === 'vite-plugin-pwa')?.api;
    },
    // buildStart runs after every configResolved hook (where the PWA
    // plugin computes its precache additions) and before its closeBundle
    // hook generates sw.js — the one window where the precache entry list
    // is both complete and still editable. Match by path basename rather
    // than the exact string so a prefixed entry (e.g. under a non-root
    // Vite `base`) can't dodge the filter, without also catching
    // unrelated names that merely end in "manifest.webmanifest".
    buildStart() {
      pwaApi?.extendManifestEntries((entries) => entries.filter((entry) => {
        const url = typeof entry === 'string' ? entry : entry.url;
        return url.split('/').pop() !== 'manifest.webmanifest';
      }));
    },
  };
}

async function maybeVisualizer() {
  if (!analyze) return null;
  try {
    const { visualizer } = await import('rollup-plugin-visualizer');
    return visualizer({
      filename: 'dist/stats.html',
      template: 'treemap',
      gzipSize: true,
      brotliSize: true,
      open: false,
    });
  } catch {
    console.warn(
      'ANALYZE=true requires rollup-plugin-visualizer. Install with: ' +
      'npm i -D rollup-plugin-visualizer',
    );
    return null;
  }
}

export default defineConfig(async () => ({
  plugins: [
    react(),
    await maybeVisualizer(),
    ...(await maybeCompression()),
    VitePWA({
      registerType: 'autoUpdate',
      // Emit ``<link rel="manifest" crossorigin="use-credentials">`` so the
      // browser sends the ``vsession`` cookie when it (re)fetches the
      // manifest. The backend reads that cookie to personalise the manifest's
      // ``shortcuts`` with the signed-in user's overlays (the Android
      // long-press / desktop jump-list app shortcuts). Without credentials the
      // manifest request is anonymous and no per-user shortcuts appear.
      useCredentials: true,
      includeAssets: ['fonts/**/*', 'icon.svg', 'icon-board.svg'],
      manifest: {
        name: 'Volley Scoreboard',
        short_name: 'Volley',
        description: 'Touch-friendly volleyball scoreboard controller',
        theme_color: '#1a1a2e',
        background_color: '#1a1a2e',
        display: 'standalone',
        orientation: 'any',
        start_url: '/',
        icons: [
          {
            // Primary, resolution-independent icon. Drawn maskable-safe (key
            // art centred within the inner 80%), so it doubles as the maskable
            // source. Regenerate the PNG siblings below from this file with
            // scripts/regenerate-icons.sh whenever you edit it.
            src: 'icon.svg',
            sizes: 'any',
            type: 'image/svg+xml',
            purpose: 'any maskable',
          },
          {
            src: 'icon-192x192.png',
            sizes: '192x192',
            type: 'image/png',
            purpose: 'any maskable',
          },
          {
            src: 'icon-512x512.png',
            sizes: '512x512',
            type: 'image/png',
            purpose: 'any maskable',
          },
        ],
      },
      workbox: {
        // Apply the new SW immediately on install and take control of
        // every open client without waiting for tabs to close. The
        // manager UI is operator-facing (no consumer flows that would
        // break mid-action from a hot swap), and the previous
        // wait-for-tab-close default meant operators had to force-reload
        // /manage after every release before the new bundle's denylist
        // and route surface took effect. Pair with
        // ``registerType: 'autoUpdate'`` above so the SW upgrade is
        // genuinely automatic rather than only-in-theory.
        skipWaiting: true,
        clientsClaim: true,
        // woff2 covers the Material Icons subset. An icon font has no
        // readable fallback, so an installed PWA that came up offline
        // without it would paint blank boxes for every control.
        globPatterns: ['**/*.{js,css,html,svg,ttf,otf,woff2}'],
        navigateFallback: 'index.html',
        navigateFallbackDenylist: [
          /^\/api/, /^\/fonts/, /^\/pwa/, /^\/health/, /^\/metrics(\/|\?|$)/,
          /^\/overlay/, /^\/ws(\/|\?|$)/, /^\/static/,
          /^\/(create|delete|list|manage)(\/|\?|$)/,
          // Server-rendered match-history surfaces. Without these the SW
          // would serve the SPA shell and the operator would land back on
          // the scoreboard instead of the report / index page.
          /^\/match(es)?(\/|\?|$)/,
          // Public event (tournament) page — server-rendered as well. The
          // owner's "Open shared page" would otherwise get the SPA shell.
          /^\/event(\/|\?|$)/,
          // Public spectator (follow) page is server-rendered Jinja
          // — it must reach the backend so the WS hand-off resolves
          // the overlay id. Without this entry the SW would replay
          // the SPA shell and a fan opening the share URL would see
          // the operator's scoreboard instead of the read-only view.
          /^\/follow(\/|\?|$)/,
        ],
        runtimeCaching: [
          {
            urlPattern: /^https:\/\/fonts\.googleapis\.com\/.*/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts-stylesheets',
              expiration: { maxEntries: 10, maxAgeSeconds: 60 * 60 * 24 * 365 },
            },
          },
          {
            urlPattern: /^https:\/\/fonts\.gstatic\.com\/.*/i,
            handler: 'CacheFirst',
            options: {
              cacheName: 'google-fonts-webfonts',
              expiration: { maxEntries: 30, maxAgeSeconds: 60 * 60 * 24 * 365 },
              cacheableResponse: { statuses: [0, 200] },
            },
          },
        ],
      },
    }),
    serveManifestFromNetwork(),
  ],
  build: {
    rollupOptions: {
      output: {
        // Split the two dependency groups that change on completely
        // different cadences from one another and from app code. React and
        // the router are on every route, so they belong in a long-lived
        // chunk a release of ours never invalidates; react-colorful is only
        // reachable from the customization surfaces, so keeping it separate
        // means the login and board entry paths never download it.
        //
        // Must be the function form: Vite 8 bundles with rolldown, which
        // rejects the Rollup object form ("manualChunks is not a function").
        manualChunks(id) {
          if (!id.includes('node_modules')) return undefined;
          // Checked first — the react-* alternation below must not claim it.
          if (id.includes('node_modules/react-colorful')) return 'vendor-color';
          if (/node_modules\/(react|react-dom|react-router|scheduler)\//.test(id)) {
            return 'vendor-react';
          }
          return undefined;
        },
      },
    },
  },
  server: {
    port: 3000,
    // Let the dev server / vitest read one level above the frontend
    // root: the overlay-renderer tests import the plain scripts under
    // ../overlay_static/ via ``?raw``.
    fs: { allow: ['..'] },
    proxy: {
      // The visual gallery uses the backend's isolated HTML examples and
      // renderer assets on the same origin in both dev and production.
      '/overlay-preview': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
        ws: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: './src/test/setup.ts',
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html', 'lcov'],
      include: ['src/**/*.{ts,tsx}'],
      // Exclude generated types, the test harness itself, and entry shims
      // that are exercised by integration paths but not by unit tests.
      exclude: [
        'src/api/schema.d.ts',
        'src/test/**',
        'src/main.tsx',
        'src/PreviewApp.tsx',
      ],
      // Thresholds act as a regression floor — pinned tightly below
      // current coverage at the time of introduction so a drop fails CI
      // and a recovery pass can ratchet them upward. Bump these whenever
      // you raise coverage; do not lower them to make CI green.
      thresholds: {
        lines: 82,
        statements: 80,
        functions: 69,
        branches: 71,
      },
    },
  },
}));
