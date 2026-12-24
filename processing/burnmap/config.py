"""Every fixed input of the analysis lives here."""

import os
from pathlib import Path

# The imagery is a public bucket: no credentials, and skip GDAL's slow directory listing.
os.environ["GDAL_DISABLE_READDIR_ON_OPEN"] = "EMPTY_DIR"
os.environ["AWS_NO_SIGN_REQUEST"] = "YES"
os.environ["GDAL_HTTP_MAX_RETRY"] = "3"
os.environ["GDAL_HTTP_RETRY_DELAY"] = "1"

PROJECT_DIR = Path(__file__).resolve().parents[2]
FIRES_DIR = PROJECT_DIR / "processing" / "fires"
DATA_DIR = PROJECT_DIR / "data"
OUTPUT_DIR = DATA_DIR / "fires"
REFERENCE_DIR = DATA_DIR / "reference"

STAC_URL = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-l2a"

CRS = "EPSG:32720"  # UTM 20S, the native projection of every tile used here
RESOLUTION = 20  # metres: native size of B8A, B12 and SCL, so they are never resampled
PIXEL_HA = RESOLUTION * RESOLUTION / 10_000
WORKERS = 8  # parallel band reads per fire
FIRE_WORKERS = 3  # fires processed at once with --all

# Area of interest, the same rule for every fire: official perimeter, holes filled, buffered.
AOI_BUFFER_M = 1200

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

# Minimum mapping unit used by IDECOR for the 2024 fires, applied to every fire: 2 ha = 50 pixels.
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
