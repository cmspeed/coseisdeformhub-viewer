// Runs assets/layer_download.js in Node against a hosted product: for each named layer, fetch it by
// byte ranges, write the COG, and record timings and bytes (checked afterwards by check_cogs.py).
// Also checks that a stale index (wrong probe) is refused.
//
//   node tests/layer_download.test.mjs LAYERS_JSON OUT_DIR [LAYER ...]   (from generator/)

import { readFile, writeFile, mkdir } from 'node:fs/promises';

// The module is plain ES (as the browser loads it); without a package.json Node would read a .js file as
// CommonJS, so it is imported from its source.
const source = await readFile(new URL('../../assets/layer_download.js', import.meta.url), 'utf8');
const { readLayer, encodeCOG, fileName, StaleIndexError, verifyProbe } =
    await import('data:text/javascript,' + encodeURIComponent(source));

const [indexPath, outDir, ...names] = process.argv.slice(2);
const index = JSON.parse(await readFile(indexPath, 'utf8'));
await mkdir(outDir, { recursive: true });
const layers = index.layers.filter(l => names.length === 0 || names.includes(l.name));
const summary = { url: index.url, layers: [] };

const stale = structuredClone(layers[0]);
stale.probe.sha256 = '0'.repeat(64);
try {
    await verifyProbe(index.url, stale);
    summary.stale_index_refused = false;
} catch (e) {
    summary.stale_index_refused = e instanceof StaleIndexError;
}

for (const layer of layers) {
    const t0 = performance.now();
    const values = await readLayer(index.url, layer);
    const t1 = performance.now();
    const parts = await encodeCOG(values, layer, { source: index.url });
    const t2 = performance.now();
    const bytes = parts.reduce((n, p) => n + p.length, 0);
    const out = `${outDir}/${fileName(index.url, layer)}`;
    await writeFile(out, Buffer.concat(parts.map(p => Buffer.from(p.buffer, p.byteOffset, p.length))));
    const row = { name: layer.name, storage: layer.storage, fetched_mb: +(layer.bytes / 1e6).toFixed(1),
                  fetch_s: +((t1 - t0) / 1000).toFixed(1), encode_s: +((t2 - t1) / 1000).toFixed(1),
                  cog_mb: +(bytes / 1e6).toFixed(1), file: out };
    summary.layers.push(row);
    console.log(JSON.stringify(row));
}
await writeFile(`${outDir}/summary.json`, JSON.stringify(summary, null, 1));
console.log('stale index refused:', summary.stale_index_refused);
