"""Write data/overview.json, the data of the fire selector: python -m burnmap.overview"""

import argparse
import json

import geopandas as gpd
import shapely
from shapely.geometry import shape

from . import config, fires, reference

PROVINCE_PATH = config.REFERENCE_DIR / "province.geojson"
OUT_PATH = config.DATA_DIR / "overview.json"
# (simplification tolerance in metres, smallest ring kept in hectares)
PROVINCE_DETAIL = (1000, 1000)
SILHOUETTE_DETAIL = (60, 4)
LOCATION_DETAIL = (300, 25)
MAX_BYTES = 200_000


def refresh():
    geometry = shape(reference.features("provincia")[0]["geometry"])
    frame = gpd.GeoSeries([geometry], crs="EPSG:4326").to_crs(config.CRS)
    simplified = frame.simplify(200).to_crs("EPSG:4326").iloc[0]
    reference.write_collection(PROVINCE_PATH, [({}, reference.geojson_geometry(simplified))])


def simplify(geometry, tolerance, min_ha):
    """Simplified polygons without specks or pinholes (the largest polygon is always kept)."""
    parts = sorted(shapely.get_parts(geometry.simplify(tolerance)), key=lambda p: -p.area)
    smallest = min_ha * 10_000
    kept = [
        shapely.Polygon(p.exterior, [r for r in p.interiors if shapely.Polygon(r).area >= smallest])
        for i, p in enumerate(parts) if i == 0 or p.area >= smallest
    ]
    return shapely.MultiPolygon(kept)


def _number(value):
    value = round(value, 1) + 0.0  # + 0.0 turns -0.0 into 0.0
    return f"{value:.1f}".removesuffix(".0")


def svg_path(geometry, left, top, unit):
    """SVG path of a polygon in metres, as (x, y) in `unit` metres from the top-left corner.

    Draw it with fill-rule evenodd: holes are separate subpaths.
    """
    subpaths = []
    for polygon in shapely.get_parts(geometry):
        for ring in (polygon.exterior, *polygon.interiors):
            points = []
            for x, y in ring.coords[:-1]:
                point = f"{_number((x - left) / unit)} {_number((top - y) / unit)}"
                if not points or point != points[-1]:
                    points.append(point)
            if len(points) > 1 and points[0] == points[-1]:
                points.pop()
            if len(points) >= 3:
                subpaths.append("M" + "L".join(points) + "Z")
    return "".join(subpaths)


def build():
    if not PROVINCE_PATH.exists():
        raise FileNotFoundError(f"{PROVINCE_PATH} is missing: run python -m burnmap.overview --refresh")
    province = gpd.read_file(PROVINCE_PATH).to_crs(config.CRS).geometry.iloc[0]
    province = simplify(province, *PROVINCE_DETAIL)
    west, south, east, north = province.bounds

    entries = []
    for slug in fires.slugs():
        fire = fires.load(slug)
        stats = json.loads((fire.out_dir / "stats.json").read_text())
        validation = json.loads((fire.out_dir / "validation.json").read_text())
        perimeter = fire.perimeter()
        left, bottom, right, top = perimeter.bounds
        located = simplify(perimeter, *LOCATION_DETAIL)
        centre = perimeter.centroid
        entries.append({
            "slug": slug,
            "name": fire.name,
            "start_date": fire.start_date,
            "idecor_ha": fire.published["idecor"]["ha"],
            "our_ha": stats["total_burned_ha"],
            "iou": validation["shape_vs_idecor"]["iou"],
            "main_cover": fire.main_cover,
            "silhouette": {
                "width_km": round((right - left) / 1000, 2),
                "height_km": round((top - bottom) / 1000, 2),
                "path": svg_path(simplify(perimeter, *SILHOUETTE_DETAIL), left, top, 100),
            },
            "location": {
                "x_km": round((centre.x - west) / 1000, 1),
                "y_km": round((north - centre.y) / 1000, 1),
                "path": svg_path(located, west, north, 1000),
            },
        })
    return {
        "province": {
            "width_km": round((east - west) / 1000, 1),
            "height_km": round((north - south) / 1000, 1),
            "path": svg_path(province, west, north, 1000),
        },
        "fires": sorted(entries, key=lambda e: e["start_date"]),
    }


def main():
    parser = argparse.ArgumentParser(prog="python -m burnmap.overview", description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="re-download the province outline")
    if parser.parse_args().refresh:
        refresh()
    data = json.dumps(build(), ensure_ascii=False, separators=(",", ":")) + "\n"
    OUT_PATH.write_text(data, encoding="utf-8")
    print(f"Written {OUT_PATH}: {len(data.encode()):,} bytes")
    if len(data.encode()) > MAX_BYTES:
        print("WARNING: overview.json is larger than 200 kB")


if __name__ == "__main__":
    main()
