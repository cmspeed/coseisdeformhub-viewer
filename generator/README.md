# Viewer data tools

The page reads the archive's catalog (`catalog.json` at the root of `COSEIS-ONE_STOP_SHOP/` on
aria-share, made by coseis-sar) and, for each dataset, files in
`deformhub-viewer/pngs/<event_id>/<dataset_id>/` (`pngs_urgent/` for the urgent tab) on aria-share.
These tools make those files from the products:

| Tool | Writes, in `data/pngs/<event_id>/<dataset_id>/` (or `data/pngs_urgent/`) |
|---|---|
| `generate_pngs_from_catalog.py` | SAR images (`los`, `wrapped`, `wrapped_overlay`, `range`, `azimuth`) and `metadata.json` |
| `generate_optical_pngs.py` | optical images (`horizontal`, `horizontal_overlay`, `east`, `north`, `uncertainty`) and `metadata.json` |
| `build_layer_index.py` | `layers.json` (single-layer downloads) |
| `sync_to_s3.py` | uploads them to aria-share |

`viewer_datasets.py` lists a set's datasets from the catalog, with the dataset ids the page uses
(`../assets/coseis_catalog.js`). `archive_urls.py` holds the archive's public address and
`excluded_jobs.json` the datasets left out of the viewer.

In production coseis-sar runs these after each catalog sync (`python -m aria_coseis.viewer`) and
coseis-publish uploads the result. Run them by hand only to backfill or repair. The dataset id
function in `viewer_datasets.py` is copied into `aria_coseis/viewer.py`; keep them in step.

## Setup

Install [pixi](https://pixi.sh), then from this folder:

```bash
pixi install
```

## Inputs

- **The catalog:** read from aria-share by default; `--catalog FILE` reads a local copy.
- **A local copy of the archive** (`ARCHIVE_ROOT`), laid out like `COSEIS-ONE_STOP_SHOP/` on
  aria-share. Its files must be identical to the hosted ones (the layer indexes record byte
  offsets). Set the path in your shell, never in a tracked file.

## Updating the viewer

After products are added to or replaced in the archive (and the catalog lists them), from this
folder:

```bash
export ARCHIVE_ROOT=/path/to/archive
export DEFORMHUB_NC_ROOT=$ARCHIVE_ROOT/HISTORIC_EVENTS

pixi run python generate_pngs_from_catalog.py [--event-id ID]              # SAR, archive
pixi run python generate_pngs_from_catalog.py --set urgent [--event-id ID] # SAR, urgent
pixi run python generate_optical_pngs.py --mirror $ARCHIVE_ROOT [--only ID]
pixi run python build_layer_index.py --mirror $ARCHIVE_ROOT [--only DATASET_ID ...]
pixi run python build_layer_index.py --mirror $ARCHIVE_ROOT --set urgent [--only DATASET_ID ...]
```

Then upload the new files (see Upload). Nothing is committed for new products. If images of
existing datasets changed, bump `imageVersion` in `../assets/coseisdeformhub_viewer.html` in a PR.

## Point it at the .nc files

Each product's `url` in the catalog is an aria-share URL. If the
`HISTORIC_EVENTS` tree is on a local disk, pass that directory and the files are
read in place (the part of the URL after `/HISTORIC_EVENTS/` is appended to it):

```bash
export DEFORMHUB_NC_ROOT=/path/to/HISTORIC_EVENTS   # or --local-root
```

Files missing locally are skipped (logged as failed), not downloaded, to avoid
S3 egress. Only with `--allow-download` is the 3-4 GB `.nc` fetched into
`data/cache/` and deleted after rendering. Keep the local path out of git:
set it in your shell, not in a tracked file.

## Run

Try one event first and look at the PNGs:

```bash
pixi run python generate_pngs_from_catalog.py --event-id ci38457511
```

Full run (resumable: finished datasets are skipped; the watchdog restarts the
generator if it crashes and stops after one clean pass). One dataset takes ~4-5
minutes and can use ~60 GB of RAM for large frames.

```bash
DEFORMHUB_PYTHON="$(pixi run which python)" nohup ./watchdog.sh > /dev/null 2>&1 &
tail -f data/pngs/_run_full.log
```

Or split it across N parallel processes (each takes every Nth dataset and has
its own logs, `data/pngs/_run_shard<I>of<N>.log`); size N to the machine's RAM:

```bash
DEFORMHUB_PYTHON="$(pixi run which python)" ./run_parallel.sh 6
tail -f data/pngs/_run_shard*of6.log
```

Useful options: `--event-id ID` (repeatable), `--shard I/N`, `--only-job-id DATASET_ID`,
`--start N` / `--limit N`, `--catalog PATH`, `--set urgent`, `--output-dir DIR`.

The urgent tab's `.nc` files are in `URGENT_RESPONSE/`, next to `HISTORIC_EVENTS/`, and are found
from the same `DEFORMHUB_NC_ROOT`.

Afterwards:
- `grep -c "not found locally" data/pngs/_run_*.log` should be 0 when
  `DEFORMHUB_NC_ROOT` is set.
- Failures: `grep '"status": "error"' data/pngs/_generation_log*.jsonl`; run the
  generator again to retry them.

## Upload

Needs AWS credentials with write access to the bucket:

```bash
pixi run python sync_to_s3.py --bucket <bucket> --profile <profile> --dry-run
pixi run python sync_to_s3.py --bucket <bucket> --profile <profile>
# urgent-response tab
pixi run python sync_to_s3.py --bucket <bucket> --profile <profile> \
    --source data/pngs_urgent --prefix pngs_urgent
```

Log files (`_*`) are never uploaded; they contain local paths.

Files are uploaded with `Cache-Control: max-age=3600`, so browsers pick up
regenerated PNGs within an hour. To make everyone see them right away, bump
`imageVersion` in `../assets/coseisdeformhub_viewer.html`; it changes every PNG
URL (`?v=<n>`), so no cached copy is reused.

Files uploaded before the cache-control flag was added have no such header. To
set it on them once without re-uploading:

```bash
aws s3 cp s3://<bucket>/COSEIS-ONE_STOP_SHOP/deformhub-viewer/pngs/ \
  s3://<bucket>/COSEIS-ONE_STOP_SHOP/deformhub-viewer/pngs/ --recursive \
  --metadata-directive REPLACE --cache-control max-age=3600 \
  --exclude '*' --include '*.png' --content-type image/png --profile <profile>
```

## Conventions baked into the PNGs

- **LOS displacement and range offsets:** positive = ground motion toward the
  satellite. Raw values from the `.nc`.
- **Azimuth offsets:** values from the `.nc`, with the sign stored in the
  product (no flip), so the PNG matches what a user downloads. The archive's
  `azimuthPixelOffsets` are positive *along* the flight direction on both
  ascending and descending tracks (topsApp writes them positive against it; the
  archive flips the layer and says so in its description).
- **Offset color scales:** each offset map gets its own symmetric scale at the
  98th percentile of |offset|, but never narrower than 3 quantization steps
  (~0.66 m azimuth). LOS uses the 2-98th percentile.
- **Map overlay:** `wrapped_overlay.png` is resampled so its rows are evenly
  spaced in Web Mercator, so it lands in the right place when pinned to the
  lat/lon bounds in `metadata.json`.

## Housekeeping

- `excluded_jobs.json` lists datasets never to (re)generate, with the reason.
- `PNG_VERSION` in `generate_pngs_from_catalog.py` is stamped into each
  `metadata.json`; bump it when rendering changes and the next run redoes every
  dataset rendered by an older version.
- `layers.json` (single-layer downloads) comes from `build_layer_index.py`;
  rebuild and upload it whenever a product file changes, even under the same
  name, or the viewer falls back to the full netCDF.
- `generate_stac_catalog.py` and `../stac/` still describe the catalogs this
  repo used to hold; they are not updated from the archive's catalog yet.
