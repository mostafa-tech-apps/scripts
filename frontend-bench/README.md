# Next.js vs TanStack Start

The same small shop built twice: an SSR list of 100 products with a client-side search box, an SSR
detail page and a JSON API route. Raw numbers are in `results/results.json`.

Versions: Next.js 16.5.3, TanStack Start 1.170.3 (Vite 8, Nitro 3), React 19.3.1, Node 22.

| Measure | Next.js | TanStack Start |
|---|---|---|
| `node_modules` | 396 MB (32 packages) | 147 MB (120 packages) |
| Production build | 3.2 s | 0.9 s |
| Dev server to first page | 1.6 s | 1.1 s |
| Docker image (compressed) | 103 MB | 80 MB |
| App files in the image | 63 MB | 1.6 MB |
| Browser JavaScript (gzip) | 141 KB, 7 files | 113 KB, 2 files |
| HTML of the list page, raw / gzip | 27 KB / 4.2 KB | 23 KB / 3.6 KB |
| Interactive, throttled browser | 417 ms | 339 ms |
| First contentful paint | 144 ms | 148 ms |
| Page load event | 323 ms | 233 ms |
| List page, requests/s (p99) | 408 (148 ms) | 1,147 (68 ms) |
| Detail page, requests/s (p99) | 514 (122 ms) | 2,068 (36 ms) |
| API route, requests/s (p99) | 1,537 (54 ms) | 7,019 (13 ms) |
| Server memory, idle / peak | 35 / 110 MB | 19 / 64 MB |
| Server startup | 0.40 s | 0.23 s |

## Method

- Server: one Node process, 2 CPUs, 1 GB. Load: `wrk`, 50 connections, 20 s warmup, median of
  three 15 s runs. Load generator on 2 other CPUs of the same machine.
- Browser: Chromium, empty cache, 40 ms latency, 10 Mbit/s down, CPU slowed 4x, median of 7 loads.
  "Interactive" is when typing in the search box filters the list.

## Limits

- Every page is rendered on each request. Next.js can prerender or cache pages like these, which
  this test turns off and which would change its server numbers a lot.
- TanStack Start was built to serve pre-gzipped assets; it does not compress HTML by default,
  Next.js does. `wrk` asks for no compression, so this does not affect the server numbers.
- A tiny app: in a real one, your own code and data access are a much larger share of the cost.

## Run it

```sh
(cd ../backend-bench && ./build.sh)          # provides the load generator image
for a in next tanstack; do (cd $a && npm ci); docker build -t fe-$a $a; done
bench/run.py                                 # needs Playwright with Chromium
```
