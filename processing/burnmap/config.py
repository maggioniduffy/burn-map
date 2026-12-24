"""Every fixed input of the analysis lives here."""

import os
from pathlib import Path

# The imagery is a public bucket: no credentials, and skip GDAL's slow directory listing.
os.environ["GDAL_DISABLE_READDIR_ON_OPEN"] = "EMPTY_DIR"
os.environ["AWS_NO_SIGN_REQUEST"] = "YES"
os.environ["GDAL_HTTP_MAX_RETRY"] = "3"
os.environ["GDAL_HTTP_RETRY_DELAY"] = "1"

PROJECT_DIR = Path(__file__).resolve().parents[2]
AOI_PATH = PROJECT_DIR / "processing" / "aoi.geojson"
DEFAULT_OUT = PROJECT_DIR / "data" / "output"

FIRE_NAME = "Capilla del Monte wildfire"
FIRE_START = "2024-09-19"

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"

# Two MGRS tiles per date. Order matters: the first valid pixel wins in the mosaic.
ITEM_IDS = {
    "pre": ("S2B_20JLL_20240918_0_L2A", "S2B_20JLM_20240918_0_L2A"),
    "post": ("S2A_20JLL_20241003_0_L2A", "S2A_20JLM_20241003_0_L2A"),
}

BBOX = (-64.68, -31.05, -64.27, -30.66)  # lon/lat: west, south, east, north
CRS = "EPSG:32720"  # UTM 20S, the native projection of both tiles
RESOLUTION = 20  # metres: native size of B8A, B12 and SCL, so they are never resampled
PIXEL_HA = RESOLUTION * RESOLUTION / 10_000
WORKERS = 8

# Scene Classification Layer values that make a pixel unusable on either date.
MASKED_SCL = {
    0: "nodata",
    1: "saturated_or_defective",
    3: "cloud_shadow",
    6: "water",
    8: "cloud_medium_probability",
    9: "cloud_high_probability",
    10: "thin_cirrus",
    11: "snow_or_ice",
}

# USGS reference dNBR thresholds. NOT calibrated for Cordoba vegetation.
# (name, label, lower bound inclusive, upper bound exclusive)
CLASSES = (
    ("low", "Low severity", 0.10, 0.27),
    ("moderate_low", "Moderate-low severity", 0.27, 0.44),
    ("moderate_high", "Moderate-high severity", 0.44, 0.66),
    ("high", "High severity", 0.66, None),
)

# Minimum mapping unit used by IDECOR for the 2024 fires: 2 ha = 50 pixels.
MIN_PATCH_PIXELS = 50

# True color display: the same linear stretch plus gamma on both dates, so that
# differences between the two pictures are real and not an artefact of contrast.
STRETCH_MAX_REFLECTANCE = 0.25
GAMMA = 1.4
IMAGE_MAX_SIDE = 2400
JPEG_QUALITY = 85

# Web generalisation of the polygons only (areas are always computed from the raster):
# class speckles under VECTOR_MIN_PIXELS are merged into a neighbouring burned class,
# then edges are simplified. The burned/unburned footprint is not changed by the merge.
VECTOR_MIN_PIXELS = 4
SIMPLIFY_TOLERANCE_M = 30
MAX_GEOJSON_BYTES = 5_000_000

LIMITATIONS = (
    "Severity thresholds are USGS reference values and are not calibrated for Cordoba vegetation.",
    "No field validation: dNBR measures spectral change, not ground-observed damage.",
    "The images are from 2024-09-18 and 2024-10-03; changes unrelated to the fire between "
    "those dates (harvest, ploughing, leaf growth) also affect dNBR.",
    "Pixels classified as cloud, shadow, water, snow or invalid on either date are excluded; "
    "the automatic scene classification can mistake burn scars for shadow or water.",
    "Only the area of interest is measured, and burned patches under 2 ha are dropped.",
    "Unburned islands inside the fire perimeter are not counted as burned area.",
    "Map polygons are generalised for the web; hectares come from the 20 m raster.",
)
