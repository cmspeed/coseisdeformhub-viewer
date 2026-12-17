"""The viewer's datasets, read from the archive's catalog (catalog.json, made by coseis-sar), with
the dataset ids the page uses (assets/coseis_catalog.js). A dataset's images, metadata.json and
layers.json go in <out>/<event_id>/<dataset_id>/."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from typing import Any

from archive_urls import ARCHIVE_URL_ROOT

CATALOG_URL = ARCHIVE_URL_ROOT + "catalog.json"
SETS = {"archive": "pngs", "urgent": "pngs_urgent"}  # set -> image folder on aria-share


def load(source: str = CATALOG_URL) -> dict[str, Any]:
    """The catalog, from a local file or a URL."""
    if source.startswith("http"):
        with urllib.request.urlopen(source, timeout=60) as r:
            return json.load(r)
    return json.loads(Path(source).read_text())


def dataset_id(product: dict[str, Any], sensor: str, set_: str) -> str:
    title = product["path"].split("/")[2].rsplit("_", 1)[0]
    if sensor == "optical":
        return f"{title}-OPT"
    if set_ == "archive":
        return product["job"]["name"]
    return f"{title}-{product['orbit_direction'][0].upper()}{product['track']:03d}"


def datasets(catalog: dict[str, Any], set_: str, sensors: tuple[str, ...] = ("sar", "optical")
             ) -> list[dict[str, Any]]:
    """One entry per product of the set: event, dataset id, sensor, product URL and footprint."""
    out = []
    for e in catalog["events"]:
        group = e.get("products", {}).get(set_, {})
        for sensor in sensors:
            for p in group.get(sensor, []):
                out.append({
                    "event_id": e["event_id"], "event_title": e["title"],
                    "epicenter": {"latitude": e["latitude"], "longitude": e["longitude"]},
                    "job_id": dataset_id(p, sensor, set_), "sensor": sensor,
                    "orbit": p.get("orbit_direction"),
                    "track": f"{p['track']:03d}" if "track" in p else None,
                    "nc_url": p["url"], "path": p["path"],
                })
    return out
