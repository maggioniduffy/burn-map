"""Run the whole pipeline: python -m burnmap <slug> | --all"""

import argparse
import time
from concurrent.futures import ProcessPoolExecutor

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from rasterio.transform import Affine

from . import config, fires, localities, outputs, science, sources


def mask_of(geometry, transform, shape):
    return rasterize([geometry], out_shape=shape, transform=transform, dtype="uint8").astype(bool)


def window_of(mask):
    """Slices of the smallest rectangle containing every True pixel."""
    rows, cols = np.nonzero(mask.any(axis=1))[0], np.nonzero(mask.any(axis=0))[0]
    return slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)


def check_coverage(scenes, inside):
    """Fail if any AOI pixel lacks data on either date (cloud is data, masked later)."""
    for date, scene in scenes.items():
        missing = inside & (scene["scl"] == 0)
        for band in sources.REFLECTANCE_BANDS:
            missing |= inside & np.isnan(scene[band])
        if missing.any():
            raise RuntimeError(f"{date}: {science.area_ha(missing.sum())} ha of the AOI has no data")


def analyse(scenes, inside):
    """dNBR clipped to AOI and cloud/water mask, plus the cleaned severity classes."""
    masked = science.scl_mask(scenes["pre"]["scl"], scenes["post"]["scl"])
    index = {d: science.nbr(s["nir08"], s["swir22"]) for d, s in scenes.items()}
    unmasked = science.dnbr(index["pre"], index["post"])
    change = np.where(inside & ~masked, unmasked, np.float32(np.nan))

    classes = science.classify(change)
    burned = science.drop_small_patches(classes > 0)
    dropped = int((classes > 0).sum() - burned.sum())
    classes[~burned] = 0
    return change, classes, dropped, unmasked


def masked_report(scenes, inside, classes, unmasked):
    """How much the SCL mask removed, and how much of that sits inside the burn scar."""
    enclosed = science.enclosed_by(classes > 0, inside)
    masked = inside & science.scl_mask(scenes["pre"]["scl"], scenes["post"]["scl"])
    # What the hidden pixels would have said: a diagnostic only, never added to the totals.
    looks_burned = unmasked >= unmasked.dtype.type(config.CLASSES[0][2])

    def figures(selected):
        return {
            "ha": science.area_ha(selected.sum()),
            "enclosed_in_scar_ha": science.area_ha((selected & enclosed).sum()),
            "enclosed_with_dnbr_burned_ha": science.area_ha((selected & enclosed & looks_burned).sum()),
        }

    return {
        "either_date": figures(masked),
        "by_date_and_scl_class": {
            date: {
                name: figures(inside & (scene["scl"] == value))
                for value, name in config.MASKED_SCL.items()
                if (inside & (scene["scl"] == value)).any()
            }
            for date, scene in scenes.items()
        },
    }


def choose_localities(fire, perimeter, bbox):
    frame = gpd.read_file(fire.localities_path)
    distances = frame.to_crs(config.CRS).distance(perimeter)
    candidates = [
        {"name": row.localidad, "tipo": row.tipo, "lon": row.geometry.x, "lat": row.geometry.y,
         "distance_m": float(distance)}
        for row, distance in zip(frame.itertuples(), distances)
    ]
    return localities.choose(candidates, fire.place, bbox)


def build_stats(fire, items, bbox, inside, classes, dropped, masked, places):
    counts = [int((classes == n).sum()) for n in range(1, len(config.CLASSES) + 1)]
    total = sum(counts)
    return {
        "fire": {
            "slug": fire.slug,
            "name": fire.name,
            "place": fire.place,
            "department": fire.department,
            "start_date": fire.start_date,
            "image_dates": fire.image_dates,
            "main_cover": fire.main_cover,
        },
        "localities": places,
        "images": {
            date: [
                {
                    "id": item_id,
                    "datetime": items[item_id].properties["datetime"],
                    "processing_baseline": items[item_id].properties.get("s2:processing_baseline"),
                    "boa_offset_already_applied": items[item_id].properties["earthsearch:boa_offset_applied"],
                }
                for item_id in ids
            ]
            for date, ids in fire.images.items()
        },
        "thresholds": {name: {"min": lo, "max": hi} for name, _, lo, hi in config.CLASSES},
        "total_burned_ha": science.area_ha(total),
        "classes": [
            {
                "class": name,
                "label": label,
                "area_ha": science.area_ha(count),
                "percent": round(100 * count / total, 2) if total else 0.0,
            }
            for (name, label, _, _), count in zip(config.CLASSES, counts)
        ],
        "aoi_ha": science.area_ha(inside.sum()),
        "masked_in_aoi": masked,
        "dropped_small_patches_ha": science.area_ha(dropped),
        "min_patch_ha": science.area_ha(config.MIN_PATCH_PIXELS),
        "image_coordinates": outputs.image_corners(bbox),
        "limitations": fire.limitations(),
    }


def run(fire):
    """Process one fire and return a printable report."""
    started = time.monotonic()
    out = fire.out_dir
    perimeter = fire.perimeter()
    aoi = fires.aoi_from_perimeter(perimeter)
    bbox = fires.bbox_from_aoi(aoi)

    items = sources.fetch_items(fire.images)
    transform, shape = sources.analysis_grid(bbox)
    scenes, added = sources.load(fire.images, items, transform, shape)
    inside = mask_of(aoi, transform, shape)
    check_coverage(scenes, inside)

    out.mkdir(parents=True, exist_ok=True)
    for date, scene in scenes.items():
        outputs.write_true_color(out / f"{date}_true_color.jpg", scene, transform, bbox)
    change, classes, dropped, unmasked = analyse(scenes, inside)

    rows, cols = window_of(inside)
    cropped = transform * Affine.translation(cols.start, rows.start)
    outputs.write_dnbr(out / "dnbr.tif", change[rows, cols], cropped)
    vector = outputs.write_severity(out / "severity.geojson", classes, transform)

    stats = build_stats(fire, items, bbox, inside, classes, dropped,
                        masked_report(scenes, inside, classes, unmasked),
                        choose_localities(fire, perimeter, bbox))
    outputs.write_json(out / "stats.json", stats)

    lines = [f"\n== {fire.slug}: bbox {bbox}, grid {shape[1]}x{shape[0]}",
             "Pixels added by each item: " + ", ".join(f"{i} {n:,}" for i, n in added.items()),
             f"Total burned: {stats['total_burned_ha']:,.2f} ha (AOI {stats['aoi_ha']:,.2f} ha)"]
    for entry in stats["classes"]:
        difference = vector["polygon_area_ha"][entry["class"]] - entry["area_ha"]
        lines.append(f"  {entry['label']:<24}{entry['area_ha']:>12,.2f} ha  {entry['percent']:>6.2f} %"
                     f"  (polygons {difference:+,.1f} ha)")
    lines.append(f"Masked in AOI: {stats['masked_in_aoi']['either_date']['ha']:,.2f} ha; "
                 f"dropped small patches: {stats['dropped_small_patches_ha']:,.2f} ha")
    lines.append("Localities: " + ", ".join(p["name"] for p in stats["localities"]))
    lines.append(f"severity.geojson: {vector['bytes']:,} bytes, {vector['gzip_bytes']:,} gzipped; "
                 f"dnbr.tif: {(out / 'dnbr.tif').stat().st_size:,} bytes")
    if vector["bytes"] > config.MAX_GEOJSON_BYTES:
        lines.append("WARNING: severity.geojson is larger than the web budget")
    lines.append(f"Written to {out} in {time.monotonic() - started:.1f} s")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(prog="python -m burnmap", description=__doc__)
    parser.add_argument("slug", nargs="?", help="a fire in processing/fires")
    parser.add_argument("--all", action="store_true", help="every fire")
    args = parser.parse_args()
    selected = fires.select(parser, args.slug, args.all)
    if len(selected) == 1:
        print(run(selected[0]))
        return
    with ProcessPoolExecutor(config.FIRE_WORKERS) as pool:
        for report in pool.map(run, selected):
            print(report, flush=True)


if __name__ == "__main__":
    main()
