"""
Viewer images of the optical (COSEIS_OPT) products of the archive's catalog: east, north and
uncertainty on a UTM grid, reprojected to lon/lat. Writes <out>/<event_id>/<dataset_id>/:
horizontal.png, east.png, north.png, uncertainty.png (panel images), horizontal_overlay.png (the map
overlay) and metadata.json (bounds, colour limits, image windows).

    pixi run python generate_optical_pngs.py --mirror ARCHIVE_ROOT [--catalog CATALOG]
        [--out data/pngs] [--only EVENT_ID]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import netCDF4  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from osgeo import gdal  # noqa: E402
from PIL import Image  # noqa: E402

import viewer_datasets  # noqa: E402

gdal.UseExceptions()
RES_DEG = 0.0003  # ~30 m, the product spacing
MAX_OVERLAY_DIM = 4096
SIG = 2.0  # arrows only where motion >= SIG * uncertainty
LAYERS = ("eastDisplacement", "northDisplacement", "horizontalUncertainty")


def nice(v: float) -> float:
    steps = np.array([0.25, 0.5, 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10, 12, 15, 20])
    return float(steps[np.searchsorted(steps, v)] if v <= steps[-1] else np.ceil(v))


def to_lonlat(nc_path: Path) -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """(3, rows, cols) east/north/sigma on a north-up lon/lat grid, and its extent."""
    with netCDF4.Dataset(nc_path) as nc:
        g = nc["science/grids/data"]
        arrs = [g[v][:].filled(np.nan).astype(np.float32) for v in LAYERS]
        gt = [float(v) for v in g["crs"].GeoTransform.split()]
        wkt = g["crs"].spatial_ref
    ny, nx = arrs[0].shape
    mem = gdal.GetDriverByName("MEM").Create("", nx, ny, 3, gdal.GDT_Float32)
    mem.SetGeoTransform(gt)
    mem.SetProjection(wkt)
    for i, a in enumerate(arrs, 1):
        mem.GetRasterBand(i).WriteArray(a)
        mem.GetRasterBand(i).SetNoDataValue(np.nan)
    warped = gdal.Warp("", mem, format="MEM", dstSRS="EPSG:4326", xRes=RES_DEG, yRes=RES_DEG,
                       resampleAlg="bilinear", srcNodata=np.nan, dstNodata=np.nan,
                       outputType=gdal.GDT_Float32)
    arr = warped.ReadAsArray().astype(np.float32)
    wg = warped.GetGeoTransform()
    lon_min, lat_max = wg[0], wg[3]
    return arr, (lon_min, lon_min + wg[1] * warped.RasterXSize,
                 lat_max + wg[5] * warped.RasterYSize, lat_max)


def figure(data: np.ndarray, extent: tuple[float, float, float, float], title: str, cmap: str,
           vmin: float, vmax: float, label: str, epi: tuple[float, float], out: Path,
           arrows: tuple[np.ndarray, np.ndarray] | None = None) -> None:
    fig = Figure(figsize=(10, 6), dpi=100)
    ax = fig.add_subplot(111)
    lon_min, lon_max, lat_min, lat_max = extent
    im = ax.imshow(data, extent=(lon_min, lon_max, lat_min, lat_max), cmap=cmap, vmin=vmin,
                   vmax=vmax, interpolation="nearest", origin="upper")
    ax.set_aspect(1 / np.cos(np.deg2rad((lat_min + lat_max) / 2)))
    if arrows is not None:
        e, n = arrows
        step = max(1, int(max(data.shape) / 28))
        cc, rr = np.meshgrid(np.arange(step // 2, data.shape[1], step),
                             np.arange(step // 2, data.shape[0], step))
        ee, nn = e[rr, cc], n[rr, cc]
        ok = np.isfinite(ee) & np.isfinite(nn)
        lon = lon_min + (cc + 0.5) * (lon_max - lon_min) / data.shape[1]
        lat = lat_max - (rr + 0.5) * (lat_max - lat_min) / data.shape[0]
        ax.quiver(lon[ok], lat[ok], ee[ok], nn[ok], color="black", scale=vmax * 22,
                  scale_units="width", width=0.0022, headwidth=4)
    ax.plot(*epi, marker="*", markersize=15, markeredgecolor="black", markerfacecolor="yellow")
    cb = fig.colorbar(im, ax=ax, extend="both" if vmin < 0 else "max")
    cb.set_label(label)
    ax.set_title(title)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    fig.tight_layout()
    fig.savefig(out, format="png", bbox_inches="tight", dpi=100)
    plt.close(fig)


def mercator_rows(img: np.ndarray, lat_max: float, lat_min: float) -> np.ndarray:
    """Resample rows from equal-latitude to equal-Mercator spacing (map image sources)."""
    def my(lat: np.ndarray | float) -> np.ndarray:
        return np.log(np.tan(np.pi / 4 + np.deg2rad(lat) / 2))

    n = img.shape[0]
    lat_out = np.rad2deg(2 * np.arctan(np.exp(np.linspace(my(lat_max), my(lat_min), n))) - np.pi / 2)
    rows = np.rint((lat_out - lat_max) / (lat_min - lat_max) * (n - 1)).astype(int)
    return img[np.clip(rows, 0, n - 1)]


def overlay(data: np.ndarray, vmax: float, extent: tuple[float, float, float, float],
            out: Path) -> None:
    rgba = plt.get_cmap("viridis")(np.clip(data / vmax, 0, 1))
    rgba[~np.isfinite(data), 3] = 0
    pil = Image.fromarray(mercator_rows((rgba * 255).astype(np.uint8), extent[3], extent[2]),
                          mode="RGBA")
    pil.thumbnail((MAX_OVERLAY_DIM, MAX_OVERLAY_DIM), Image.LANCZOS)
    pil.save(out, format="PNG")


def day(d: str) -> str:
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}"


def render(nc_path: Path, url: str, out: Path) -> None:
    with netCDF4.Dataset(nc_path) as nc:
        a = {k: nc.getncattr(k) for k in nc.ncattrs()}
    arr, extent = to_lonlat(nc_path)
    east, north, sig = arr
    mag = np.hypot(east, north)
    valid = np.isfinite(mag) & np.isfinite(sig)
    detected = valid & (mag >= SIG * sig)
    lim = nice(float(np.nanpercentile(mag[detected] if detected.any() else mag[valid], 99)))
    slim = nice(float(np.nanpercentile(sig[valid], 95)))
    out.mkdir(parents=True, exist_ok=True)
    epi = (float(a["event_longitude"]), float(a["event_latitude"]))
    head = f"{a['usgs_event_title']}\nOptical (Sentinel-2), horizontal displacement"
    det = lambda x: np.where(detected, x, np.nan)  # noqa: E731
    figure(east, extent, f"{head}\nEast", "RdBu_r", -lim, lim,
           "East displacement (m, + = east)", epi, out / "east.png")
    figure(north, extent, f"{head}\nNorth", "RdBu_r", -lim, lim,
           "North displacement (m, + = north)", epi, out / "north.png")
    figure(mag, extent, f"{head}\nHorizontal magnitude (arrows: direction where motion \u2265 2\u03c3)",
           "viridis", 0, lim, "Horizontal displacement (m)", epi, out / "horizontal.png",
           arrows=(det(east), det(north)))
    overlay(mag, lim, extent, out / "horizontal_overlay.png")
    figure(sig, extent, f"{head}\nUncertainty (1\u03c3)", "magma_r", 0, slim,
           "Horizontal uncertainty, 1\u03c3 (m)", epi, out / "uncertainty.png")

    paths = sorted(a.get("source_paths", "").split())
    recipes = sorted(a.get("source_composite_recipe", "").replace(" ", "").split("+"))
    contrib = json.loads(a["contributing_events"])
    meta = {
        "event_id": a["usgs_event_id"], "job_id": out.name, "product": "optical",
        "product_name": a["product_name"], "product_version": a["product_version"],
        "event_title": a["usgs_event_title"],
        "bounds": dict(zip(("lon_min", "lon_max", "lat_min", "lat_max"), extent)),
        "color_limits": {"east": [-lim, lim], "north": [-lim, lim], "horizontal": [0, lim],
                         "uncertainty": [0, slim]},
        "detected_fraction": round(float(detected.sum() / valid.sum()), 4),
        "median_sigma_m": round(float(np.nanmedian(sig[valid])), 3),
        "far_field_shift_subtracted": a.get("far_field_shift_subtracted") == "true",
        "pre_start": day(a["first_pre_acquisition"]), "post_end": day(a["last_post_acquisition"]),
        "paths": paths, "recipes": recipes,
        "contributing_events": [c["event_id"] for c in contrib],
        "url": url,
    }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"{out.parent.name:11s} {out.name:70s} limit {lim:5.2f} sigma95 {slim:5.2f} "
          f"detected {meta['detected_fraction']:.3f}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mirror", type=Path, required=True, help="local copy of COSEIS-ONE_STOP_SHOP")
    ap.add_argument("--catalog", default=viewer_datasets.CATALOG_URL)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent / "data" / "pngs")
    ap.add_argument("--only", help="one USGS event id")
    a = ap.parse_args()
    for ds in viewer_datasets.datasets(viewer_datasets.load(a.catalog), "archive", ("optical",)):
        if not a.only or ds["event_id"] == a.only:
            render(a.mirror / ds["path"], ds["nc_url"], a.out / ds["event_id"] / ds["job_id"])


if __name__ == "__main__":
    main()
