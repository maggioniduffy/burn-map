# Burn severity processing

Maps the burn severity of wildfires in Córdoba, Argentina, from two Sentinel-2 L2A images per
fire, one before and one after. Six fires are defined in [`fires/`](fires):

| Slug | Images (before, after) |
| --- | --- |
| `caminiaga-2021` | 2021-09-24, 2021-10-14 |
| `ambul-2022` | 2022-11-23, 2022-12-03 |
| `villa-carlos-paz-2023` | 2023-10-04, 2023-10-14 |
| `villa-yacanto-2024` | 2024-08-26, 2024-09-20 |
| `capilla-del-monte-2024` | 2024-09-18, 2024-10-03 |
| `quebrada-del-condorito-2025` | 2025-10-08, 2025-10-23 |

## Run

Requires Python 3.13 (the version used here) and internet access. No account or API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r processing/requirements.txt
cd processing
../.venv/bin/python -m burnmap --all             # or one slug
../.venv/bin/python -m burnmap.validate --all    # or one slug
../.venv/bin/python -m burnmap.overview
../.venv/bin/python -m unittest                  # offline tests
```

These read the committed reference data in `data/reference` (only the images are downloaded).
`burnmap.validate --refresh` downloads the fire perimeters, neighbouring fires, localities and
hotspots again, and `burnmap.overview --refresh` the province outline.

## Add a fire

Add one file, `fires/<slug>.json` (copy an existing one): name, place, department, start date,
main cover, the Sentinel-2 item ids for each date, the IDECOR layer year and an attribute that
selects exactly one feature, and the published figures. Then:

```bash
../.venv/bin/python -m burnmap.validate <slug> --refresh   # downloads its reference data
../.venv/bin/python -m burnmap <slug>
../.venv/bin/python -m burnmap.validate <slug>
../.venv/bin/python -m burnmap.overview
```

## Outputs

`data/fires/<slug>/`:

| File | Content |
| --- | --- |
| `pre_true_color.jpg`, `post_true_color.jpg` | True color, Web Mercator, same extent and contrast |
| `dnbr.tif` | dNBR, 20 m, EPSG:32720, clipped to the area of interest and masked |
| `severity.geojson` | One feature per severity class, simplified for the web |
| `stats.json` | Fire, localities, hectares, image ids, thresholds, image corners, limitations |
| `validation.json` | Comparison with IDECOR, FIRMS and neighbouring fires |
| `agreement.jpg` | Where this map and IDECOR agree: yellow both, blue only ours, pink only IDECOR; white dots are fire detections over 1 km from our scar |

`data/overview.json` holds the list of fires and simplified shapes for the selector page.

Always show hectares from these JSON files. The shapes are generalised, so measuring them
gives different areas.

## Method

1. NBR = (B8A - B12) / (B8A + B12), at the native 20 m.
2. dNBR = NBR before - NBR after. Burning lowers NBR, so burned ground is positive.
3. Pixels flagged by the SCL band as cloud, shadow, snow, water or invalid on either date
   are excluded.
4. Severity uses the USGS reference thresholds: 0.10, 0.27, 0.44 and 0.66.
5. Burned patches under 2 ha are dropped.

**Area of interest.** The same rule for every fire: IDECOR's official perimeter, holes filled,
buffered by 1.2 km. The image box is the bounds of that area, rounded outward to 0.01 degree. The run stops
if any part of the area of interest has no image data.

**Reflectance offset.** Since baseline 04.00, ESA adds 1000 to the pixel values. Earth Search
removes it from some files and says so in `earthsearch:boa_offset_applied`, although the band
metadata still lists an offset of -0.1. The code follows the flag, so the offset is never
applied twice.

## Limitations

- The thresholds are not calibrated for Córdoba vegetation, and there is no field validation.
- Any other change between the two dates inside the area of interest counts as burned.
- SCL can mistake burn scars for water or shadow, and can miss thin cloud or smoke.
  `stats.json` reports the masked hectares.
- Because the area of interest comes from IDECOR, ground burned more than 1.2 km beyond the
  official perimeter is not measured, and agreement with IDECOR is not a fully independent test.
