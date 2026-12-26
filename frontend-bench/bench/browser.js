// Loads each page in Chromium on a throttled connection and prints one JSON result.
const { chromium } = require('playwright');
const zlib = require('zlib');

const base = process.argv[2];
const RUNS = 7;
const median = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];

async function load(browser, path) {
  const context = await browser.newContext(); // empty cache every time
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', {
    offline: false, latency: 40, downloadThroughput: 10e6 / 8, uploadThroughput: 5e6 / 8,
  });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  const responses = [];
  page.on('response', (r) => responses.push(r));
  const errors = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));

  const t0 = Date.now();
  await page.goto(base + path, { waitUntil: 'commit' });
  const result = {};
  if (path === '/') {
    // Interactive = typing in the search box actually filters the list.
    const input = page.locator('input');
    await input.waitFor();
    for (;;) {
      await input.fill('');
      await input.fill('Product 1');
      if ((await page.locator('li').count()) === 12) break;
      if (Date.now() - t0 > 20000) throw new Error('never became interactive');
      await page.waitForTimeout(20);
    }
    result.interactive_ms = Date.now() - t0;
  }
  await page.waitForLoadState('networkidle');
  Object.assign(result, await page.evaluate(() => ({
    fcp_ms: performance.getEntriesByName('first-contentful-paint')[0]?.startTime,
    load_ms: performance.getEntriesByType('navigation')[0].loadEventEnd,
  })));
  result.bytes = {};
  for (const r of responses) {
    const type = r.request().resourceType();
    const body = await r.body().catch(() => Buffer.alloc(0));
    const b = (result.bytes[type] ??= { files: 0, raw: 0, gzip: 0, compressed: 0 });
    b.files++;
    b.raw += body.length;
    b.gzip += zlib.gzipSync(body).length; // same compressor for both apps
    if ((await r.allHeaders())['content-encoding']) b.compressed++;
  }
  result.errors = errors;
  await context.close();
  return result;
}

(async () => {
  const browser = await chromium.launch();
  const out = {};
  for (const path of ['/', '/products/7']) {
    const runs = [];
    for (let i = 0; i < RUNS; i++) runs.push(await load(browser, path));
    out[path] = { bytes: runs[0].bytes, errors: runs.flatMap((r) => r.errors) };
    for (const k of ['interactive_ms', 'fcp_ms', 'load_ms'])
      if (runs[0][k] !== undefined) out[path][k] = Math.round(median(runs.map((r) => r[k])));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
