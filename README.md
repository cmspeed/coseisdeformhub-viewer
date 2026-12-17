# Coseismic Deformation Hub viewer

Live site: https://gracebato.github.io/coseisdeformhub-viewer/ (deployed from `master`).

This repo holds the page and the tools that make its files. Everything the page shows is read from
aria-share: the archive's catalog (`COSEIS-ONE_STOP_SHOP/catalog.json`, made by coseis-sar), each
dataset's images, `metadata.json` and `layers.json` (`COSEIS-ONE_STOP_SHOP/deformhub-viewer/`), and
the products.

## Run it locally

```bash
python3 -m http.server 8000
```
Then open http://localhost:8000/assets/coseisdeformhub_viewer.html (add `?set=urgent` for the
urgent-response tab). No data is needed locally.

## New products

Once the catalog lists them, make their files and upload them
([generator/README.md](generator/README.md)). Nothing is committed here for new products.

Sign conventions: LOS and range + = toward the satellite; azimuth + = along the flight direction;
optical east + = east, north + = north.
