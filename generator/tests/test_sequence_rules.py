"""Tests for sequence_rules.py (from generator/: pixi run pytest tests)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sequence_rules as rules  # noqa: E402

DAY = 864e5
BBOX = (120.0, -10.0, 121.0, -9.0)


def q(mag: float, day: float, lat: float = -9.5, lon: float = 120.5) -> dict[str, float]:
    return {"mag": mag, "time_ms": day * DAY, "lat": lat, "lon": lon}


def test_reach_grows_with_magnitude() -> None:
    assert rules.reach_km(5.5) < rules.reach_km(7.8)
    assert 30 < rules.reach_km(5.5) < 35


def test_distance_zero_inside_box() -> None:
    assert rules.dist_to_bbox_km(-9.5, 120.5, BBOX) == 0
    assert 100 < rules.dist_to_bbox_km(-9.5, 122.0, BBOX) < 115


def test_window_from_scene_names() -> None:
    ref = ["S1A_IW_SLC__1SDV_20260823T102430_20260823T102457_000000_000000_0000"]
    sec = ["S1A_IW_SLC__1SDV_20260617T102430_20260617T102457_000000_000000_0000"]
    t0, t1 = rules.window_ms(ref, sec)
    assert t0 == rules.scene_ms(sec[0], end=True) and t1 == rules.scene_ms(ref[0])
    assert t0 < t1


def test_contained_by_time_and_reach() -> None:
    quakes = {
        "main": q(7.8, 10, lat=-8.2),  # outside the box, within an M7.8 rupture length + 30 km
        "small_far": q(5.5, 10, lat=-7.0),  # outside the box and beyond an M5.5 reach
        "early": q(6.0, 1),  # before the window
        "inside": q(5.6, 12),
        "made_for": q(5.5, 11, lat=-6.0),  # far, but the product was made for it
    }
    got = rules.contained(quakes, (5 * DAY, 20 * DAY), BBOX, made_for=["made_for"])
    assert got == ["main", "made_for", "inside"]


def test_mainshock_and_relations() -> None:
    quakes = {"a": q(6.0, 1), "b": q(6.1, 2), "c": q(7.8, 3), "d": q(5.5, 4), "e": q(7.8, 5)}
    assert rules.mainshock(quakes, quakes) == "e"  # tie: the later one
    main = quakes["c"]
    assert rules.relation(quakes["a"], main) == "foreshock"
    assert rules.relation(quakes["d"], main) == "aftershock"
    assert rules.relation(quakes["e"], main) == "doublet partner"
