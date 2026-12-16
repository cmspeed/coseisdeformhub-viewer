# Tests

Run from `generator/`.

- `test_sequence_rules.py`: which earthquakes a product contains and how a sequence's earthquakes relate
  (`sequence_rules.py`). Offline: `pixi run pytest tests`.

Single-layer downloads (need network access to aria-share):

- `layer_download.test.mjs`: runs `assets/layer_download.js` in Node (>= 18) against a hosted product and
  writes COGs. Behind a TLS-inspecting proxy, set `NODE_EXTRA_CA_CERTS` to the system CA bundle.
- `check_cogs.py`: checks those COGs against the same layers read by GDAL from a local copy of the netCDF:
  valid COG (GDAL's validator, full check), identical pixels, geotransform, CRS and nodata.
- `viewer.test.mjs`: drives the page in headless Chromium (Playwright), opens the Download menu and
  downloads two layers through the UI.

```
pixi run python build_layer_index.py --mirror ARCHIVE_ROOT --only m_71_ridgecrest_earthquake_sequence-A064
node tests/layer_download.test.mjs ../metadata/ci38457511/m_71_ridgecrest_earthquake_sequence-A064/layers.json out losDisplacement rangePixelOffsets
pixi run python tests/check_cogs.py out/summary.json ARCHIVE_ROOT/<path of the product>.nc
```
