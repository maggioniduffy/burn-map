"""Run the whole pipeline: python -m burnmap [--out DIR]"""

import argparse
import time
from pathlib import Path

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from rasterio.transform import Affine

from . import config, outputs, science, sources


def aoi_mask(transform, shape):
    aoi = gpd.read_file(config.AOI_PATH).to_crs(config.CRS)
    return rasterize(aoi.geometry, out_shape=shape, transform=transform, dtype="uint8").astype(bool)


def window_of(mask):
    """Slices of the smallest rectangle containing every True pixel."""
    rows, cols = np.nonzero(mask.any(axis=1))[0], np.nonzero(mask.any(axis=0))[0]
    return slice(rows[0], rows[-1] + 1), slice(cols[0], cols[-1] + 1)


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


def build_stats(items, inside, classes, dropped, masked):
    counts = [int((classes == n).sum()) for n in range(1, len(config.CLASSES) + 1)]
    total = sum(counts)
    return {
        "fire": {"name": config.FIRE_NAME, "start_date": config.FIRE_START},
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
            for date, ids in config.ITEM_IDS.items()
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
        "image_coordinates": outputs.image_corners(),
        "limitations": list(config.LIMITATIONS),
    }


def main():
    parser = argparse.ArgumentParser(prog="python -m burnmap", description=__doc__)
    parser.add_argument("--out", type=Path, default=config.DEFAULT_OUT, help="output directory")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()

    print("Looking up Sentinel-2 items...")
    items = sources.fetch_items()
    transform, shape = sources.analysis_grid()
    print(f"Reading bands on a {shape[1]}x{shape[0]} grid at {config.RESOLUTION} m...")
    scenes = sources.load(items, transform, shape)

    for date, scene in scenes.items():
        outputs.write_true_color(out / f"{date}_true_color.jpg", scene, transform)

    inside = aoi_mask(transform, shape)
    change, classes, dropped, unmasked = analyse(scenes, inside)

    rows, cols = window_of(inside)
    cropped = transform * Affine.translation(cols.start, rows.start)
    outputs.write_dnbr(out / "dnbr.tif", change[rows, cols], cropped)
    vector = outputs.write_severity(out / "severity.geojson", classes, transform)

    stats = build_stats(items, inside, classes, dropped,
                        masked_report(scenes, inside, classes, unmasked))
    outputs.write_json(out / "stats.json", stats)

    print(f"\nTotal burned: {stats['total_burned_ha']:,.2f} ha (AOI {stats['aoi_ha']:,.2f} ha)")
    for entry in stats["classes"]:
        difference = vector["polygon_area_ha"][entry["class"]] - entry["area_ha"]
        print(f"  {entry['label']:<24}{entry['area_ha']:>12,.2f} ha  {entry['percent']:>6.2f} %"
              f"  (polygons {difference:+,.1f} ha)")
    print(f"Masked in AOI: {stats['masked_in_aoi']['either_date']['ha']:,.2f} ha; "
          f"dropped small patches: {stats['dropped_small_patches_ha']:,.2f} ha")
    print(f"severity.geojson: {vector['bytes']:,} bytes, {vector['gzip_bytes']:,} gzipped")
    if vector["bytes"] > config.MAX_GEOJSON_BYTES:
        print("WARNING: severity.geojson is larger than the web budget")
    print(f"Written to {out} in {time.monotonic() - started:.1f} s")


if __name__ == "__main__":
    main()
