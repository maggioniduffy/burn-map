"""Fire definitions (fires/<slug>.json) and what follows from them: paths, dates, AOI, image box."""

import json
import math
import re
from dataclasses import dataclass

import geopandas as gpd
import shapely

from . import config

REQUIRED = ("slug", "name", "place", "department", "start_date", "main_cover", "images",
            "idecor", "published")


@dataclass(frozen=True)
class Fire:
    slug: str
    name: str
    place: str
    department: str
    start_date: str
    main_cover: dict
    images: dict  # {"pre": [item ids], "post": [item ids]}; the first valid pixel wins
    idecor: dict  # {"year": layer year, "select": {attribute: value}}
    published: dict
    start_date_note: str | None = None

    @property
    def image_dates(self):
        dates = {}
        for when, ids in self.images.items():
            found = {re.search(r"_(\d{4})(\d{2})(\d{2})_", i).groups() for i in ids}
            if len(found) != 1:
                raise ValueError(f"{self.slug}: the {when} items must share one date")
            dates[when] = "-".join(found.pop())
        return dates

    @property
    def out_dir(self):
        return config.OUTPUT_DIR / self.slug

    @property
    def reference_dir(self):
        return config.REFERENCE_DIR / self.slug

    @property
    def perimeter_path(self):
        return self.reference_dir / "idecor_perimeter.geojson"

    @property
    def hotspots_path(self):
        return self.reference_dir / "firms_viirs_snpp.csv"

    @property
    def localities_path(self):
        return self.reference_dir / "localities.geojson"

    @property
    def neighbours_path(self):
        return self.reference_dir / "idecor_neighbours.geojson"

    def perimeter(self):
        """The committed IDECOR perimeter, in the analysis projection."""
        if not self.perimeter_path.exists():
            raise FileNotFoundError(
                f"{self.perimeter_path} is missing: run python -m burnmap.validate {self.slug} --refresh")
        return gpd.read_file(self.perimeter_path).to_crs(config.CRS).geometry.iloc[0]

    def limitations(self):
        dates = self.image_dates
        return [
            "Severity thresholds are USGS reference values and are not calibrated for Cordoba vegetation.",
            "No field validation: dNBR measures spectral change, not ground-observed damage.",
            f"The images are from {dates['pre']} and {dates['post']}; changes unrelated to the fire "
            "between those dates (harvest, ploughing, leaf growth, another fire) also affect dNBR.",
            "Pixels classified as cloud, shadow, water, snow or invalid on either date are excluded; "
            "the automatic scene classification can mistake burn scars for shadow or water.",
            "Only IDECOR's official perimeter plus 1.2 km is measured: ground burned farther out is "
            "not counted, so agreement with IDECOR is not a fully independent test.",
            "Burned patches under 2 ha are dropped.",
            "Unburned islands inside the fire perimeter are not counted as burned area.",
            "Map polygons are generalised for the web; hectares come from the 20 m raster.",
        ]


def load(slug, directory=None):
    path = (directory or config.FIRES_DIR) / f"{slug}.json"
    if not path.exists():
        raise ValueError(f"unknown fire {slug!r}: no {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [key for key in REQUIRED if key not in data]
    if missing:
        raise ValueError(f"{path.name} lacks {missing}")
    if data["slug"] != slug:
        raise ValueError(f"{path.name} declares slug {data['slug']!r}")
    if not (data["images"].get("pre") and data["images"].get("post")):
        raise ValueError(f"{path.name} needs pre and post images")
    fire = Fire(**data)
    if not fire.image_dates["pre"] < fire.image_dates["post"]:
        raise ValueError(f"{path.name}: the pre image must be older than the post image")
    return fire


def slugs(directory=None):
    return sorted(p.stem for p in (directory or config.FIRES_DIR).glob("*.json"))


def select(parser, slug, everything):
    """The fires named on the command line: one slug, or --all."""
    if bool(slug) == everything:
        parser.error("give one fire slug, or --all")
    return [load(s) for s in (slugs() if everything else [slug])]


def fill_holes(geometry):
    parts = shapely.get_parts(geometry)
    return shapely.union_all([shapely.Polygon(part.exterior) for part in parts])


def aoi_from_perimeter(perimeter):
    """Perimeter (metres) with holes filled and buffered. Holes the buffer closes are filled too."""
    return fill_holes(fill_holes(perimeter).buffer(config.AOI_BUFFER_M))


def bbox_from_aoi(aoi):
    """(west, south, east, north) in degrees: AOI bounds rounded outward to 0.01."""
    west, south, east, north = gpd.GeoSeries([aoi], crs=config.CRS).to_crs("EPSG:4326").total_bounds

    def outward(value, direction):
        # round() first so that a value already on the step is not pushed one step further.
        return direction(round(float(value) * 100, 6)) / 100

    return (outward(west, math.floor), outward(south, math.floor),
            outward(east, math.ceil), outward(north, math.ceil))
