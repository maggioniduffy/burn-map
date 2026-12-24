# Reference data

Third-party data used to define each fire's area of interest and to check the burn maps.
Retrieved on 2026-12-24. From `processing/`, these download the files again:

```bash
../.venv/bin/python -m burnmap.validate --all --refresh
../.venv/bin/python -m burnmap.overview --refresh
```

## IDECOR

Source: IDECOR WFS, <https://idecor-ws.mapascordoba.gob.ar/geoserver/idecor/wfs>.
Attribution: Dirección Gestión de Riesgos (Gobierno de Córdoba) / IDECOR.
Licence: Creative Commons BY-SA, as stated for platform data in
<https://www.idecor.gob.ar/terminos-y-condiciones/>. These files, including our changes to
them, and the shapes derived from them in `data/overview.json`, stay under BY-SA. Keep them
separate from our own layers.

| File | Layer | Changes |
| --- | --- | --- |
| `<slug>/idecor_perimeter.geojson` | `area_quemada_<year>`, one feature | Reprojected to EPSG:4326, rounded to 6 decimals |
| `<slug>/idecor_neighbours.geojson` | `area_quemada_2021` to `2026`: other fires overlapping the area of interest | Clipped to it, a few attributes kept |
| `<slug>/localities.geojson` | `localidad_punto`, points inside the image box | Name and type kept |
| `province.geojson` | `provincia` | Simplified (200 m) |

The feature of each fire is set in `processing/fires/<slug>.json` (year and selector).

**Condorito date.** The 2025 layer gives 2024-10-10 for feature `id_sicc` 11892. FIRMS shows
that fire from 2025-10-10 to 2025-10-17, so we use 2025-10-10. The downloaded file keeps the
original attribute.

## NASA FIRMS

`<slug>/firms_viirs_snpp.csv`: VIIRS S-NPP 375 m active fire, country file for Argentina,
`https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/<year>/viirs-snpp_<year>_Argentina.csv`.
Only the rows inside the fire's image box, dated from the first image to the second.
Credit: NASA FIRMS.
