"""Writers for the files the web map consumes."""

import gzip
import json
import warnings

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.features import shapes, sieve
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from shapely.geometry import mapping, shape

from . import config, science


def image_corners():
    """Lon/lat corners of the images, in MapLibre order: TL, TR, BR, BL."""
    west, south, east, north = config.BBOX
    return [[west, north], [east, north], [east, south], [west, south]]


def write_true_color(path, scene, transform):
    """RGB JPEG in Web Mercator. A lon/lat box is an exact rectangle there, so no wedges."""
    west, south, east, north = transform_bounds("EPSG:4326", "EPSG:3857", *config.BBOX)
    ratio = (east - west) / (north - south)
    side = config.IMAGE_MAX_SIDE
    width, height = (side, round(side / ratio)) if ratio >= 1 else (round(side * ratio), side)
    target = from_bounds(west, south, east, north, width, height)

    rgb = np.zeros((3, height, width), dtype="uint8")
    for channel, band in enumerate(("red", "green", "blue")):
        warped = np.full((height, width), np.nan, dtype="float32")
        reproject(
            scene[band], warped,
            src_transform=transform, src_crs=config.CRS, src_nodata=np.nan,
            dst_transform=target, dst_crs="EPSG:3857", dst_nodata=np.nan,
            resampling=Resampling.bilinear,
        )
        scaled = np.clip(np.nan_to_num(warped) / config.STRETCH_MAX_REFLECTANCE, 0, 1)
        rgb[channel] = np.round(scaled ** (1 / config.GAMMA) * 255)

    # MapLibre places the picture from the corners in stats.json, so the JPEG carries no
    # georeferencing (and GDAL is told not to write an .aux.xml sidecar).
    with rasterio.Env(GDAL_PAM_ENABLED=False), warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(path, "w", driver="JPEG", width=width, height=height,
                           count=3, dtype="uint8", quality=config.JPEG_QUALITY) as dst:
            dst.write(rgb)


def write_dnbr(path, values, transform):
    with rasterio.open(path, "w", driver="GTiff", width=values.shape[1], height=values.shape[0],
                       count=1, dtype="float32", crs=config.CRS, transform=transform,
                       nodata=np.nan, compress="deflate", predictor=3, tiled=True,
                       blockxsize=256, blockysize=256) as dst:
        dst.write(values.astype("float32"), 1)


def write_severity(path, classes, transform):
    """One MultiPolygon feature per class. Returns size and area-difference figures."""
    polygons, numbers = [], []
    burned = classes > 0
    # High severity is rare and patchy, so it is left out of the speckle merge.
    view = sieve(classes, config.VECTOR_MIN_PIXELS, connectivity=4,
                 mask=burned & (classes < len(config.CLASSES)))
    for geometry, value in shapes(view, mask=burned, connectivity=4, transform=transform):
        polygons.append(shape(geometry))
        numbers.append(int(value))
    # The classes form a coverage (no overlaps), so simplify shared edges only once:
    # this removes the pixel staircase without opening gaps between classes.
    simplified = shapely.coverage_simplify(np.array(polygons), config.SIMPLIFY_TOLERANCE_M)

    frame = gpd.GeoDataFrame({"number": numbers}, geometry=simplified, crs=config.CRS)
    frame = frame[~frame.geometry.is_empty].to_crs("EPSG:4326")

    features, polygon_ha = [], {}
    for number, (name, label, lower, upper) in enumerate(config.CLASSES, start=1):
        parts = frame.geometry[frame.number == number].values
        # Snap to 5 decimals (about 1 m) with GEOS so that rounding cannot break validity.
        merged = shapely.set_precision(shapely.union_all(parts), 1e-5)
        geometry = mapping(merged)
        geometry["coordinates"] = _rounded(geometry.get("coordinates", []))
        features.append({
            "type": "Feature",
            "properties": {
                "class": name,
                "label": label,
                "dnbr_min": lower,
                "dnbr_max": upper,
                "area_ha": science.area_ha((classes == number).sum()),
            },
            "geometry": geometry,
        })
        polygon_ha[name] = gpd.GeoSeries([merged], crs="EPSG:4326").to_crs(config.CRS).area.iloc[0] / 10_000

    data = json.dumps({"type": "FeatureCollection", "features": features},
                      separators=(",", ":")).encode()
    path.write_bytes(data)
    return {
        "bytes": len(data),
        "gzip_bytes": len(gzip.compress(data, mtime=0)),
        "polygon_area_ha": {name: round(ha, 1) for name, ha in polygon_ha.items()},
    }


def _rounded(coordinates):
    if isinstance(coordinates, (int, float)):
        return round(coordinates, 5)
    return [_rounded(c) for c in coordinates]


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")
