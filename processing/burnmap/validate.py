"""Compare the burn map with IDECOR's perimeter and FIRMS hotspots: python -m burnmap.validate"""

import argparse
import csv
import io
import json
import urllib.parse
import urllib.request
import warnings

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds
from shapely.geometry import mapping

from . import agreement, config, science
from .__main__ import aoi_mask
from .sources import analysis_grid

REFERENCE_DIR = config.PROJECT_DIR / "data" / "reference"
PERIMETER_PATH = REFERENCE_DIR / "idecor_perimeter.geojson"
HOTSPOTS_PATH = REFERENCE_DIR / "firms_viirs_snpp.csv"
MAP_PATH = config.PROJECT_DIR / "docs" / "validation-map.jpg"

WFS_URL = "https://idecor-ws.mapascordoba.gob.ar/geoserver/idecor/wfs"
WFS_QUERY = {
    "service": "WFS",
    "version": "2.0.0",
    "request": "GetFeature",
    "typeNames": "idecor:area_quemada_2024",
    "outputFormat": "application/json",
    "srsName": config.CRS,
    "CQL_FILTER": "id_sicc='5465'",  # sitio_referencia "Capilla del Monte", 2024-09-19
}
FIRMS_URL = ("https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/2024/"
             "viirs-snpp_2024_Argentina.csv")
HOTSPOT_DATES = ("2024-09-18", "2024-10-03")  # the two image dates

PUBLISHED = {
    "idecor": {
        "ha": 42046,
        "source": "IDECOR, annual report 2024",
        "url": "https://obs-idecor-mapas-docs.obs.sa-argentina-1.myhuaweicloud.com/m505/"
               "informe_anual_de_areas_afectadas_por_incendios_forestales_2024.pdf",
    },
    "conae": {
        "ha": 42030,
        "as_of": "2024-10-03",
        "source": "CONAE",
        "url": "https://www.argentina.gob.ar/noticias/"
               "monitoreo-satelital-de-los-incendios-en-cordoba-y-san-luis",
    },
}

THRESHOLDS = (0.05, 0.08, 0.10, 0.12, 0.15, 0.20)
PERCENTILES = (5, 25, 50, 75, 95)
NEAR_PIXELS = 2  # 40 m
VIIRS_M = 375  # nominal pixel size of the I-band fire product
FAR_M = 1000
MAP_MAX_SIDE = 2000
# RGB of the agreement map: both, only ours, only IDECOR, far hotspots.
MAP_COLOURS = ((230, 180, 70), (50, 170, 255), (255, 70, 160), (255, 255, 255))


def download(url):
    with urllib.request.urlopen(url, timeout=50) as response:
        return response.read()


def refresh():
    """Re-download both reference files."""
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)

    collection = json.loads(download(WFS_URL + "?" + urllib.parse.urlencode(WFS_QUERY)))
    if len(collection["features"]) != 1:
        raise RuntimeError(f"expected one IDECOR feature, got {len(collection['features'])}")
    frame = gpd.GeoDataFrame.from_features(collection["features"], crs=config.CRS).to_crs("EPSG:4326")
    geometry = mapping(frame.geometry.iloc[0])
    geometry["coordinates"] = _rounded(geometry["coordinates"])
    feature = {"type": "Feature", "properties": collection["features"][0]["properties"],
               "geometry": geometry}
    PERIMETER_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": [feature]},
                                         ensure_ascii=False, separators=(",", ":")) + "\n",
                              encoding="utf-8")

    lines = download(FIRMS_URL).decode("utf-8").splitlines()
    west, south, east, north = config.BBOX
    kept = [lines[0]]
    for line, row in zip(lines[1:], csv.DictReader(io.StringIO("\n".join(lines)))):
        if (HOTSPOT_DATES[0] <= row["acq_date"] <= HOTSPOT_DATES[1]
                and west <= float(row["longitude"]) <= east
                and south <= float(row["latitude"]) <= north):
            kept.append(line)
    HOTSPOTS_PATH.write_text("\n".join(kept) + "\n", encoding="utf-8")


def _rounded(coordinates):
    if isinstance(coordinates, (int, float)):
        return round(coordinates, 6)
    return [_rounded(c) for c in coordinates]


def load_dnbr(transform, shape):
    """data/output/dnbr.tif placed on the full analysis grid (NaN outside its window)."""
    full = np.full(shape, np.nan, dtype="float32")
    with rasterio.open(config.DEFAULT_OUT / "dnbr.tif") as src:
        col = round((src.transform.c - transform.c) / config.RESOLUTION)
        row = round((transform.f - src.transform.f) / config.RESOLUTION)
        full[row:row + src.height, col:col + src.width] = src.read(1)
    return full


def burned_at(dnbr, threshold):
    """Burned mask at a threshold, with the pipeline's small-patch cleanup."""
    return science.drop_small_patches(dnbr >= dnbr.dtype.type(threshold))


def _share(value):
    return None if value is None else round(value, 4)


def area_figures(counts):
    return {
        "both_ha": science.area_ha(counts["both"]),
        "only_ours_ha": science.area_ha(counts["only_ours"]),
        "only_idecor_ha": science.area_ha(counts["only_reference"]),
        "iou": _share(counts["iou"]),
        "share_of_ours_in_idecor": _share(counts["share_of_ours_in_reference"]),
        "share_of_idecor_in_ours": _share(counts["share_of_reference_in_ours"]),
    }


def describe_set(selected, dnbr, inside, agreed):
    values = dnbr[selected & np.isfinite(dnbr)]
    percentiles = np.percentile(values, PERCENTILES) if values.size else []
    return {
        "ha": science.area_ha(selected.sum()),
        "dnbr_percentiles": {f"p{p}": round(float(v), 4) for p, v in zip(PERCENTILES, percentiles)},
        "masked_ha": science.area_ha((selected & inside & np.isnan(dnbr)).sum()),
        "outside_aoi_ha": science.area_ha((selected & ~inside).sum()),
        "dnbr_at_least_0_10_ha": science.area_ha((selected & (dnbr >= np.float32(0.10))).sum()),
        "largest_pieces_ha": [science.area_ha(n) for n in agreement.largest_pieces(selected, 5)],
        "share_within_40m_of_agreed": _share(agreement.near_share(selected, agreed, NEAR_PIXELS)),
    }


def dnbr_around(x, y, dnbr, inside, transform, radius):
    """dNBR of the pixel centres within `radius` metres of a point (before patch cleanup)."""
    reach = int(radius / config.RESOLUTION) + 1
    col = int((x - transform.c) // config.RESOLUTION)
    row = int((transform.f - y) // config.RESOLUTION)
    rows = np.arange(max(row - reach, 0), min(row + reach + 1, dnbr.shape[0]))
    cols = np.arange(max(col - reach, 0), min(col + reach + 1, dnbr.shape[1]))
    dx = transform.c + (cols + 0.5) * transform.a - x
    dy = transform.f + (rows + 0.5) * transform.e - y
    disk = dx[None, :] ** 2 + dy[:, None] ** 2 <= radius ** 2
    values = dnbr[np.ix_(rows, cols)][disk]
    finite = values[np.isfinite(values)]
    return {
        "share_outside_aoi": _share(float((~inside[np.ix_(rows, cols)][disk]).mean())),
        "median": round(float(np.median(finite)), 4) if finite.size else None,
        "max": round(float(finite.max()), 4) if finite.size else None,
        "share_at_least_0_10": _share(float((finite >= np.float32(0.10)).mean())) if finite.size else None,
    }


def hotspot_report(ours, perimeter, dnbr, inside, transform):
    """Figures for the FIRMS points, plus the UTM positions of those far from our scar."""
    with HOTSPOTS_PATH.open(newline="", encoding="utf-8") as handle:
        rows = sorted(csv.DictReader(handle),
                      key=lambda r: (r["acq_date"], int(r["acq_time"]), r["latitude"], r["longitude"]))
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", config.CRS, always_xy=True)
    xs, ys = to_utm.transform([float(r["longitude"]) for r in rows],
                              [float(r["latitude"]) for r in rows])
    distance = agreement.distance_to_area(xs, ys, ours, transform)
    in_idecor = shapely.contains_xy(perimeter, xs, ys)

    def utc(row):
        return f"{row['acq_date']}T{int(row['acq_time']) // 100:02d}:{int(row['acq_time']) % 100:02d}Z"

    per_day, far, far_xy = {}, {}, []
    for i, row in enumerate(rows):
        day = per_day.setdefault(row["acq_date"], {"count": 0, "over_1km": 0})
        day["count"] += 1
        if distance[i] <= FAR_M:
            continue
        day["over_1km"] += 1
        far_xy.append((xs[i], ys[i]))
        far.setdefault(utc(row), []).append({
            "lat": float(row["latitude"]),
            "lon": float(row["longitude"]),
            "distance_to_our_scar_m": round(float(distance[i])),
            "distance_to_idecor_m": round(float(perimeter.distance(shapely.Point(xs[i], ys[i])))),
            "inside_idecor": bool(in_idecor[i]),
            "scan_km": float(row["scan"]),
            "track_km": float(row["track"]),
            "confidence": row["confidence"],
            "frp_mw": float(row["frp"]),
            "dnbr_within_375m": dnbr_around(xs[i], ys[i], dnbr, inside, transform, VIIRS_M),
        })

    count = len(rows)

    def figures(selected):
        return {"count": int(selected.sum()), "share": _share(float(selected.sum() / count))}

    report = {
        "count": count,
        "first_detection_utc": utc(rows[0]),
        "last_detection_utc": utc(rows[-1]),
        "inside_our_scar": figures(distance == 0),
        "within_375m_of_our_scar": figures(distance <= VIIRS_M),
        "inside_idecor": figures(in_idecor),
        "over_1km_from_our_scar": figures(distance > FAR_M),
        "per_day": per_day,
        "over_1km_by_overpass": far,
    }
    return report, far_xy


def projection_report(perimeter_lonlat, perimeter_utm, total_ha, attribute_ha):
    """UTM areas are measured on the projected plane; compare with area on the ellipsoid."""
    geod = pyproj.Geod(ellps="WGS84")
    ground = abs(geod.geometry_area_perimeter(shapely.orient_polygons(perimeter_lonlat))[0]) / 10_000
    utm = perimeter_utm.area / 10_000
    return {
        "idecor_polygon_utm_ha": round(utm, 1),
        "idecor_polygon_ellipsoid_ha": round(ground, 1),
        "ellipsoid_over_utm": round(ground / utm, 6),
        "idecor_attribute_ha": attribute_ha,
        "attribute_minus_utm_ha": round(attribute_ha - utm, 1),
        "attribute_minus_ellipsoid_ha": round(attribute_ha - ground, 1),
        "our_total_ellipsoid_ha": round(total_ha * ground / utm, 1),
    }


def write_map(path, ours, idecor, far_xy, transform):
    """Agreement map over the darkened, greyed post-fire image (Web Mercator)."""
    west, south, east, north = transform_bounds("EPSG:4326", "EPSG:3857", *config.BBOX)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(config.DEFAULT_OUT / "post_true_color.jpg") as src:
            scale = min(1.0, MAP_MAX_SIDE / max(src.width, src.height))
            width, height = round(src.width * scale), round(src.height * scale)
            photo = src.read(out_shape=(3, height, width), resampling=Resampling.average)
    target = from_bounds(west, south, east, north, width, height)

    category = np.zeros(ours.shape, dtype="uint8")
    category[ours & idecor] = 1
    category[ours & ~idecor] = 2
    category[idecor & ~ours] = 3
    warped = np.zeros((height, width), dtype="uint8")
    reproject(category, warped, src_transform=transform, src_crs=config.CRS,
              dst_transform=target, dst_crs="EPSG:3857", resampling=Resampling.nearest)

    grey = photo.astype("float32").mean(axis=0) * 0.55
    rgb = np.repeat(grey[None], 3, axis=0)
    for value, colour in enumerate(MAP_COLOURS[:3], start=1):
        selected = warped == value
        for channel in range(3):
            rgb[channel][selected] = 0.8 * colour[channel] + 0.2 * rgb[channel][selected]

    to_web = pyproj.Transformer.from_crs(config.CRS, "EPSG:3857", always_xy=True)
    yy, xx = np.mgrid[:height, :width]
    for x, y in far_xy:
        px, py = ~target * to_web.transform(x, y)
        square = (np.abs(xx - px) <= 7) & (np.abs(yy - py) <= 7)
        radius = np.hypot(xx[square] - px, yy[square] - py)
        for channel in range(3):
            values = rgb[channel][square]
            values[radius <= 7] = 0
            values[radius <= 5] = MAP_COLOURS[3][channel]
            rgb[channel][square] = values

    with rasterio.Env(GDAL_PAM_ENABLED=False), warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(path, "w", driver="JPEG", width=width, height=height,
                           count=3, dtype="uint8", quality=config.JPEG_QUALITY) as dst:
            dst.write(np.round(rgb).astype("uint8"))


def main():
    parser = argparse.ArgumentParser(prog="python -m burnmap.validate", description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download the reference files")
    if parser.parse_args().refresh:
        refresh()

    transform, shape = analysis_grid()
    dnbr = load_dnbr(transform, shape)
    inside = aoi_mask(transform, shape)
    stats = json.loads((config.DEFAULT_OUT / "stats.json").read_text())
    total = stats["total_burned_ha"]

    reference = gpd.read_file(PERIMETER_PATH)
    lonlat = reference.geometry.iloc[0]
    perimeter = reference.to_crs(config.CRS).geometry.iloc[0]
    idecor = rasterize([perimeter], out_shape=shape, transform=transform, dtype="uint8").astype(bool)

    ours = burned_at(dnbr, config.CLASSES[0][2])
    if science.area_ha(ours.sum()) != total:
        raise RuntimeError(f"burned mask is {science.area_ha(ours.sum())} ha, stats.json says {total}")

    agreed = ours & idecor
    hotspots, far_xy = hotspot_report(ours, perimeter, dnbr, inside, transform)

    sensitivity = []
    for threshold in THRESHOLDS:
        mask = burned_at(dnbr, threshold)
        sensitivity.append({
            "dnbr_threshold": threshold,
            "total_ha": science.area_ha(mask.sum()),
            "iou_with_idecor": _share(agreement.agreement(mask, idecor)["iou"]),
        })

    published = {
        name: {**entry,
               "our_difference_ha": round(total - entry["ha"], 2),
               "our_difference_percent": round(100 * (total - entry["ha"]) / entry["ha"], 2)}
        for name, entry in PUBLISHED.items()
    }
    report = {
        "our_total_ha": total,
        "published": published,
        "shape_vs_idecor": {
            "idecor_rasterised_ha": science.area_ha(idecor.sum()),
            **area_figures(agreement.agreement(ours, idecor)),
        },
        "disagreement": {
            "only_ours": describe_set(ours & ~idecor, dnbr, inside, agreed),
            "only_idecor": describe_set(idecor & ~ours, dnbr, inside, agreed),
        },
        "threshold_sensitivity": {
            "note": "Sensitivity check only: the pipeline keeps the USGS threshold of 0.10. "
                    "dNBR exists only inside the area of interest, which was drawn from it.",
            "rows": sensitivity,
        },
        "firms_viirs_snpp": hotspots,
        "projection": projection_report(lonlat, perimeter, total,
                                        int(reference["area_deteccion"].iloc[0])),
    }
    out = config.DEFAULT_OUT / "validation.json"
    out.write_text(json.dumps(report, indent=2) + "\n")
    write_map(MAP_PATH, ours, idecor, far_xy, transform)

    shape_figures = report["shape_vs_idecor"]
    print(f"Ours {total:,.2f} ha; " + "; ".join(
        f"{n.upper()} {e['ha']:,} ha ({e['our_difference_percent']:+.2f} %)"
        for n, e in published.items()))
    print(f"IoU with IDECOR {shape_figures['iou']:.4f}; hotspots within {VIIRS_M} m "
          f"{hotspots['within_375m_of_our_scar']['share']:.2%} of {hotspots['count']}")
    print(f"Written {out} and {MAP_PATH}")


if __name__ == "__main__":
    main()
