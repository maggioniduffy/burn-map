# Burn severity processing

Maps the burn severity of the Capilla del Monte wildfire (Córdoba, Argentina, started
2024-09-19) from two Sentinel-2 L2A images: 2024-09-18 (before) and 2024-10-03 (after).

## Run

Requires Python 3.13 (the version used here) and internet access. No account or API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r processing/requirements.txt
cd processing
../.venv/bin/python -m burnmap      # writes to data/output, or use --out DIR
../.venv/bin/python -m unittest     # offline tests
```

## Outputs (`data/output`)

| File | Content |
| --- | --- |
| `pre_true_color.jpg`, `post_true_color.jpg` | True color, Web Mercator, same extent and contrast |
| `dnbr.tif` | dNBR, 20 m, EPSG:32720, clipped to the area of interest and masked |
| `severity.geojson` | One feature per severity class, simplified for the web |
| `stats.json` | Hectares, image ids, thresholds, image corners, limitations |

Always show hectares from `stats.json`. The GeoJSON shapes are generalised, so measuring
them gives different areas (for the tiny high severity class, about 24% less).

## Validation

```bash
cd processing
../.venv/bin/python -m burnmap.validate             # reads data/reference, offline
../.venv/bin/python -m burnmap.validate --refresh   # downloads the reference files again
```

It compares `data/output` with IDECOR's official perimeter and NASA FIRMS hotspots, and writes
`data/output/validation.json` and `docs/validation-map.jpg`. Results are explained in
[`docs/validation.md`](../docs/validation.md).

## Method

1. NBR = (B8A - B12) / (B8A + B12), at the native 20 m.
2. dNBR = NBR before - NBR after. Burning lowers NBR, so burned ground is positive.
3. Pixels flagged by the SCL band as cloud, shadow, snow, water or invalid on either date
   are excluded.
4. Severity uses the USGS reference thresholds: 0.10, 0.27, 0.44 and 0.66.
5. Only `aoi.geojson` is measured, and burned patches under 2 ha are dropped.

**Reflectance offset.** Since baseline 04.00, ESA adds 1000 to the pixel values. Earth
Search has already removed it from these files (`earthsearch:boa_offset_applied: true`),
although the band metadata still lists an offset of -0.1. The code follows the flag, so the
offset is never applied twice.

**Area of interest.** `aoi.geojson` was derived once from this same dNBR (large burned
areas plus a 1.2 km buffer) and then frozen. It is not an independent fire perimeter.

## Limitations

- The thresholds are not calibrated for Córdoba vegetation, and there is no field validation.
- Any other change between the two dates inside the area of interest counts as burned.
- SCL can mistake burn scars for water or shadow. `stats.json` reports the masked hectares.
