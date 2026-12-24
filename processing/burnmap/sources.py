"""STAC item lookup and windowed COG reading."""

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds
from rasterio.windows import Window

from . import config, science

REFLECTANCE_BANDS = ("blue", "green", "red", "nir08", "swir22")


def analysis_grid(bbox):
    """A 20 m grid covering the bbox, aligned to the Sentinel tile grid (multiples of 20 m)."""
    west, south, east, north = transform_bounds("EPSG:4326", config.CRS, *bbox, densify_pts=101)
    step = config.RESOLUTION
    # One extra ring of pixels so that reprojected images have data right up to their edges.
    west = (np.floor(west / step) - 2) * step
    south = (np.floor(south / step) - 2) * step
    east = (np.ceil(east / step) + 2) * step
    north = (np.ceil(north / step) + 2) * step
    shape = (int((north - south) / step), int((east - west) / step))
    return from_origin(west, north, step, step), shape


def fetch_items(images):
    wanted = [i for ids in images.values() for i in ids]
    catalog = Client.open(config.STAC_URL)
    search = catalog.search(collections=[config.COLLECTION], ids=wanted)
    items = {item.id: item for item in search.items()}
    missing = sorted(set(wanted) - set(items))
    if missing:
        raise RuntimeError(f"items not found in the STAC catalog: {missing}")
    return items


def read_on_grid(href, transform, shape):
    """Read the part of a COG that falls on the grid; 0 (nodata) elsewhere.

    10 m bands are averaged down to 20 m (GDAL uses the file's 2x overview).
    """
    out = None
    with rasterio.open(href) as src:
        if src.crs != rasterio.CRS.from_string(config.CRS):
            raise ValueError(f"unexpected CRS {src.crs} in {href}")
        factor = config.RESOLUTION / src.res[0]  # source pixels per grid pixel
        if not factor.is_integer() or src.res[0] != src.res[1]:
            raise ValueError(f"unexpected pixel size {src.res} in {href}")
        col = (transform.c - src.transform.c) / config.RESOLUTION
        row = (src.transform.f - transform.f) / config.RESOLUTION
        if not (col.is_integer() and row.is_integer()):
            raise ValueError(f"grid is not aligned with {href}")
        col, row = int(col), int(row)
        col0, row0 = max(col, 0), max(row, 0)
        col1 = min(col + shape[1], int(src.width / factor))
        row1 = min(row + shape[0], int(src.height / factor))
        out = np.zeros(shape, dtype=src.dtypes[0])
        if col1 > col0 and row1 > row0:
            window = Window(col0 * factor, row0 * factor, (col1 - col0) * factor, (row1 - row0) * factor)
            out[row0 - row:row1 - row, col0 - col:col1 - col] = src.read(
                1,
                window=window,
                out_shape=(row1 - row0, col1 - col0),
                resampling=rasterio.enums.Resampling.average,
            )
    return out


def load(images, items, transform, shape):
    """Mosaic the items of each date.

    Returns (scenes, added): scenes is {date: {band: array}} with reflectance bands as float32
    (NaN nodata) plus SCL, and added is {item id: pixels of the grid that only it could fill}.
    """
    jobs = [
        (date, item_id, band)
        for date, ids in images.items()
        for item_id in ids
        for band in (*REFLECTANCE_BANDS, "scl")
    ]
    added = {}
    with ThreadPoolExecutor(config.WORKERS) as pool:
        arrays = pool.map(
            lambda job: read_on_grid(items[job[1]].assets[job[2]].href, transform, shape), jobs
        )
        scenes = {date: {} for date in images}
        # pool.map keeps the job order, so "first valid wins" is deterministic.
        for (date, item_id, band), dn in zip(jobs, arrays):
            if band == "scl":
                values, empty = dn, lambda a: a == 0
            else:
                values, empty = science.reflectance(dn, items[item_id].properties), np.isnan
            if band in scenes[date]:
                mosaic = scenes[date][band]
                hole = empty(mosaic)
                mosaic[hole] = values[hole]
            else:
                hole = True
                scenes[date][band] = values
            if band == "scl":
                added[item_id] = int((hole & ~empty(values)).sum())
    return scenes, added
