// Drives the viewer branch in headless Chromium: page served from localhost (so every data request is
// cross-origin, as from GitHub Pages), Ridgecrest M7.1 A064 selected, Download menu opened, two layers
// downloaded as COGs from the hosted netCDF. layers.json is served from the branch (not deployed yet).
//
// Needs Playwright with Chromium (npm install playwright; npx playwright install chromium) and the repo
// served locally from the repo root: python3 -m http.server 8765 --bind 127.0.0.1
//
//   node tests/viewer.test.mjs OUT_DIR   (from generator/)

import { chromium } from 'playwright';
import { readFile } from 'node:fs/promises';
import path from 'node:path';

const REPO = new URL('../..', import.meta.url).pathname;
const OUT = process.argv[2];
const browser = await chromium.launch();
const context = await browser.newContext({ ignoreHTTPSErrors: true, acceptDownloads: true, viewport: { width: 1400, height: 950 } });
const page = await context.newPage();
await page.route('https://gracebato.github.io/coseisdeformhub-viewer/metadata/**/layers.json', async route => {
    const rel = new URL(route.request().url()).pathname.replace('/coseisdeformhub-viewer/', '');
    try {
        await route.fulfill({ body: await readFile(path.join(REPO, rel)), contentType: 'application/json',
                              headers: { 'Access-Control-Allow-Origin': '*' } });
    } catch {
        await route.fulfill({ status: 404, body: '' });
    }
});
const log = [];
page.on('console', m => { if (m.type() !== 'debug') log.push(`[${m.type()}] ${m.text().slice(0, 200)}`); });
page.on('pageerror', e => log.push(`[pageerror] ${e.message}`));
page.on('requestfailed', r => { if (/aria-share|cloudfront/.test(r.url())) log.push(`[requestfailed] ${r.method()} ${r.failure()?.errorText}`); });
const data = [];
page.on('request', r => { if (/aria-share|cloudfront/.test(r.url())) data.push({ method: r.method(), range: r.headers().range || null }); });

await page.goto('http://localhost:8765/assets/coseisdeformhub_viewer.html');
await page.waitForFunction(() => document.querySelectorAll('#event-select option').length > 5, null, { timeout: 90000 });
await page.selectOption('#event-select', 'ci38457511');
await page.waitForFunction(() => [...document.querySelectorAll('#dataset-select option')].some(o => o.value.endsWith('-A064')), null, { timeout: 60000 });
await page.selectOption('#dataset-select', 'm_71_ridgecrest_earthquake_sequence-A064');
await page.waitForSelector('#download-panel .layer-item', { state: 'attached', timeout: 30000 });
await page.click('#download-btn');
const sidebar = await page.$('#download-menu');
await page.screenshot({ path: `${OUT}/menu_open.png`, fullPage: false });
await (await page.$('.sidebar') || sidebar).screenshot({ path: `${OUT}/menu_sidebar.png` }).catch(() => {});
const items = await page.$$eval('#download-panel .download-item', els => els.map(e => e.innerText.replace(/\s+/g, ' ').trim()));
await page.click('#download-btn');  // close

const downloads = [];
for (const label of ['Connected components', 'LOS displacement']) {
    await page.click('#download-btn');
    const t0 = Date.now();
    const [download] = await Promise.all([
        page.waitForEvent('download', { timeout: 600000 }),
        page.click(`#download-panel .layer-item:has-text("${label}")`),
    ]);
    const file = path.join(OUT, download.suggestedFilename());
    await download.saveAs(file);
    downloads.push({ label, seconds: (Date.now() - t0) / 1000, file, status: await page.textContent('#download-progress-text') });
    if (label === 'LOS displacement') await page.screenshot({ path: `${OUT}/after_download.png` });
}
const memory = await page.evaluate(() => performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1e6) : null);
console.log(JSON.stringify({ items, downloads, data_requests: data.length, ranged: data.filter(d => d.range).length,
                             not_ranged: data.filter(d => !d.range).map(d => d.method), js_heap_mb: memory, log }, null, 1));
await browser.close();
