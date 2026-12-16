"""
Check the COGs written by layer_download.test.mjs against the same layers read by GDAL from a
local copy of the netCDF: valid COG layout, identical pixels in every band (NaN-aware), the same
heights per band for 3-D layers, same geotransform, CRS, nodata value and size. Needs GDAL's Python bindings.

    pixi run python tests/check_cogs.py SUMMARY_JSON LOCAL_NC   (from generator/)
"""

from __future__ import annotations

import json
import sys

import numpy as np
from osgeo import gdal, osr
from osgeo_utils.samples.validate_cloud_optimized_geotiff import validate

gdal.UseExceptions()


def main(summary_path: str, local_nc: str) -> None:
    summary = json.load(open(summary_path))
    failures = 0
    for row in summary["layers"]:
        cog = gdal.Open(row["file"])
        layer_path = gdal.Info(cog, format="json")["metadata"][""]["SOURCE_LAYER"]
        ref = gdal.Open(f'NETCDF:"{local_nc}":{layer_path}')
        warnings, errors, _ = validate(row["file"], full_check=True)
        a, b = cog.ReadAsArray(), ref.ReadAsArray()  # all bands (3-D layers: one band per height)
        same = cog.RasterCount == ref.RasterCount and a.shape == b.shape and np.array_equal(a, b, equal_nan=True)
        # a band's height, as GDAL's netCDF driver names it (NETCDF_DIM_<dimension>)
        dims_ok = all({k: v for k, v in cog.GetRasterBand(i).GetMetadata().items() if k.startswith("NETCDF_DIM_")}
                      == {k: v for k, v in ref.GetRasterBand(i).GetMetadata().items() if k.startswith("NETCDF_DIM_")}
                      for i in range(1, ref.RasterCount + 1))
        gt_ok = np.allclose(cog.GetGeoTransform(), ref.GetGeoTransform(), rtol=0, atol=1e-9)
        srs_a, srs_b = osr.SpatialReference(cog.GetProjection()), osr.SpatialReference(ref.GetProjection())
        crs_ok = bool(srs_a.IsSame(srs_b))
        nd_a, nd_b = cog.GetRasterBand(1).GetNoDataValue(), ref.GetRasterBand(1).GetNoDataValue()
        nd_ok = (nd_a == nd_b) or (nd_a is not None and nd_b is not None and np.isnan(nd_a) and np.isnan(nd_b))
        ovr = cog.GetRasterBand(1).GetOverviewCount()
        ok = same and dims_ok and gt_ok and crs_ok and nd_ok and not errors
        failures += not ok
        print(f"{row['name']:24s} bands {cog.RasterCount}, pixels identical {same}, heights {dims_ok}, "
              f"geotransform {gt_ok}, CRS {crs_ok}, nodata {nd_ok} ({nd_a}), "
              f"COG errors {len(errors)} warnings {len(warnings)}, overviews {ovr}, "
              f"desc '{cog.GetRasterBand(1).GetDescription()}', units '{cog.GetRasterBand(1).GetUnitType()}'")
        for msg in errors + warnings:
            print("    ", msg)
    print("ALL OK" if failures == 0 else f"{failures} FAILED")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
