"""Compare a burn map with IDECOR's perimeter and FIRMS hotspots: python -m burnmap.validate <slug> | --all"""

import argparse
import csv
import json
import warnings
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
import pyproj
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_bounds
from rasterio.warp import Resampling, reproject, transform_bounds

from . import agreement, config, fires, reference, science
from .__main__ import mask_of
from .sources import analysis_grid

THRESHOLDS = (0.05, 0.08, 0.10, 0.12, 0.15, 0.20)
PERCENTILES = (5, 25, 50, 75, 95)
NEAR_PIXELS = 2  # 40 m
VIIRS_M = 375  # nominal pixel size of the I-band fire product
FAR_M = 1000
MAP_MAX_SIDE = 2000
# RGB of the agreement map: both, only ours, only IDECOR, far hotspots.
MAP_COLOURS = ((230, 180, 70), (50, 170, 255), (255, 70, 160), (255, 255, 255))


def load_dnbr(path, transform, shape):
    """A fire's dnbr.tif placed on the full analysis grid (NaN outside its window)."""
    full = np.full(shape, np.nan, dtype="float32")
    with rasterio.open(path) as src:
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


def hotspot_report(path, ours, perimeter, dnbr, inside, transform):
    """Figures for the FIRMS points, plus the UTM positions of those far from our scar."""
    with path.open(newline="", encoding="utf-8") as handle:
        rows = sorted(csv.DictReader(handle),
                      key=lambda r: (r["acq_date"], int(r["acq_time"]), r["latitude"], r["longitude"]))
    to_utm = pyproj.Transformer.from_crs("EPSG:4326", config.CRS, always_xy=True)
    xs, ys = to_utm.transform([float(r["longitude"]) for r in rows],
                              [float(r["latitude"]) for r in rows])
    distance = agreement.distance_to_area(xs, ys, ours, transform)
    in_idecor = shapely.contains_xy(perimeter, xs, ys)
    cols = np.floor((np.asarray(xs) - transform.c) / transform.a).astype(int)
    lines = np.floor((np.asarray(ys) - transform.f) / transform.e).astype(int)
    on_grid = (lines >= 0) & (lines < inside.shape[0]) & (cols >= 0) & (cols < inside.shape[1])
    in_aoi = np.zeros(len(rows), dtype=bool)
    in_aoi[on_grid] = inside[lines[on_grid], cols[on_grid]]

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
        # The image box is large and can hold other fires; the AOI is the fire being mapped.
        "in_aoi": {
            "count": int(in_aoi.sum()),
            "within_375m": _share(float((distance[in_aoi] <= VIIRS_M).mean())) if in_aoi.any() else None,
        },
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


def write_map(path, photo_path, bbox, ours, idecor, far_xy, transform):
    """Agreement map over the darkened, greyed post-fire image (Web Mercator)."""
    west, south, east, north = transform_bounds("EPSG:4326", "EPSG:3857", *bbox)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(photo_path) as src:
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


def neighbour_report(path, ours, idecor, inside, transform, dates):
    """Other IDECOR fires overlapping the AOI, and how much of what only we mapped they explain."""
    collection = json.loads(path.read_text(encoding="utf-8"))["features"]
    if not collection:
        return []
    frame = gpd.GeoDataFrame.from_features(collection, crs="EPSG:4326").to_crs(config.CRS)
    report = []
    for row in frame.itertuples():
        overlap = mask_of(row.geometry, transform, inside.shape) & inside
        if not overlap.any():
            continue
        report.append({
            "layer_year": int(row.layer_year),
            "date": row.date,
            "locality": row.locality,
            "overlap_with_aoi_ha": science.area_ha(overlap.sum()),
            "only_ours_inside_it_ha": science.area_ha((overlap & ours & ~idecor).sum()),
            "dated_between_the_images": bool(dates["pre"] <= row.date <= dates["post"]),
        })
    return report


def run(fire):
    """Validate one processed fire and return a printable summary."""
    out = fire.out_dir
    perimeter = fire.perimeter()
    aoi = fires.aoi_from_perimeter(perimeter)
    bbox = fires.bbox_from_aoi(aoi)
    transform, shape = analysis_grid(bbox)
    dnbr = load_dnbr(out / "dnbr.tif", transform, shape)
    inside = mask_of(aoi, transform, shape)
    stats = json.loads((out / "stats.json").read_text())
    total = stats["total_burned_ha"]

    frame = gpd.read_file(fire.perimeter_path)
    lonlat = frame.geometry.iloc[0]
    idecor = mask_of(perimeter, transform, shape)

    ours = burned_at(dnbr, config.CLASSES[0][2])
    if science.area_ha(ours.sum()) != total:
        raise RuntimeError(f"burned mask is {science.area_ha(ours.sum())} ha, stats.json says {total}")

    agreed = ours & idecor
    hotspots, far_xy = hotspot_report(fire.hotspots_path, ours, perimeter, dnbr, inside, transform)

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
        for name, entry in fire.published.items()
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
                    "dNBR exists only inside the area of interest (official perimeter plus 1.2 km).",
            "rows": sensitivity,
        },
        "firms_viirs_snpp": hotspots,
        "neighbouring_idecor_fires": neighbour_report(
            fire.neighbours_path, ours, idecor, inside, transform, fire.image_dates),
        "projection": projection_report(lonlat, perimeter, total,
                                        round(frame["area_deteccion"].iloc[0])),
    }
    (out / "validation.json").write_text(json.dumps(report, indent=2) + "\n")
    write_map(out / "agreement.jpg", out / "post_true_color.jpg", bbox, ours, idecor, far_xy, transform)

    shape_figures = report["shape_vs_idecor"]
    in_aoi = hotspots["in_aoi"]
    return (f"{fire.slug}: ours {total:,.2f} ha; " + "; ".join(
        f"{n.upper()} {e['ha']:,} ha ({e['our_difference_percent']:+.2f} %)"
        for n, e in published.items())
        + f"; IoU {shape_figures['iou']:.4f}; in AOI {in_aoi['count']} hotspots, "
          f"{in_aoi['within_375m']:.2%} within {VIIRS_M} m")


def main():
    parser = argparse.ArgumentParser(prog="python -m burnmap.validate", description=__doc__)
    parser.add_argument("slug", nargs="?", help="a fire in processing/fires")
    parser.add_argument("--all", action="store_true", help="every fire")
    parser.add_argument("--refresh", action="store_true", help="re-download the reference files first")
    args = parser.parse_args()
    selected = fires.select(parser, args.slug, args.all)
    if args.refresh:
        for fire in selected:
            reference.refresh(fire)
    ready = [f for f in selected if (f.out_dir / "stats.json").exists()]
    for fire in selected:
        if fire not in ready:
            print(f"{fire.slug}: not processed yet (python -m burnmap {fire.slug}); not validated")
    if len(ready) > 1:
        with ProcessPoolExecutor(config.FIRE_WORKERS) as pool:
            for line in pool.map(run, ready):
                print(line, flush=True)
    elif ready:
        print(run(ready[0]))


if __name__ == "__main__":
    main()
