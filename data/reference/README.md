# Reference data

Third-party data used only to validate the burn map. Both files were retrieved on 2026-12-24.
`python -m burnmap.validate --refresh` (run from `processing/`) downloads them again.

## `idecor_perimeter.geojson`

- Source: IDECOR WFS, layer `idecor:area_quemada_2024`, `id_sicc` 5465 (Capilla del Monte,
  detected 2024-09-19). <https://idecor-ws.mapascordoba.gob.ar/geoserver/idecor/wfs>
- Changes: reprojected from EPSG:32720 to EPSG:4326 and rounded to 6 decimals.
- Attribution: Dirección Gestión de Riesgos (Gobierno de Córdoba) / IDECOR.
- Licence: Creative Commons BY-SA, as stated for platform data in
  <https://www.idecor.gob.ar/terminos-y-condiciones/>. This file, including our changes to it,
  stays under BY-SA. Keep it separate from our own layers.

## `firms_viirs_snpp.csv`

- Source: NASA FIRMS, VIIRS S-NPP 375 m active fire, country file for Argentina, 2024.
  <https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/2024/viirs-snpp_2024_Argentina.csv>
- Changes: only the rows inside the map's bounding box dated 2024-09-18 to 2024-10-03.
- Credit: NASA FIRMS.
