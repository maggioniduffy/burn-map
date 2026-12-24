# Burn map

Six wildfires in Córdoba, Argentina (2021 to 2025), before and after, from Sentinel-2 satellite
images: how severely the land burned, how many hectares, and how that compares with the official map.

![Fire selector: six burn scars drawn at the same scale](docs/screenshots/home.jpg)

![Capilla del Monte: before and after, with burn severity](docs/screenshots/capilla-del-monte.jpg)

<img src="docs/screenshots/phone.jpg" alt="The Ambul fire on a phone" width="300">

## Results

| Fire | This map | IDECOR (official) | Difference | Overlap (IoU) |
| --- | --- | --- | --- | --- |
| Caminiaga 2021 | 40,595 ha | 38,927 ha | +4.3 % | 0.942 |
| Ambul 2022 | 7,477 ha | 7,058 ha | +5.9 % | 0.937 |
| Villa Carlos Paz 2023 | 3,747 ha | 3,714 ha | +0.9 % | 0.974 |
| Villa Yacanto 2024 | 10,142 ha | 10,644 ha | -4.7 % | 0.929 |
| Capilla del Monte 2024 | 42,115 ha | 42,046 ha | +0.2 % | 0.956 |
| Quebrada del Condorito 2025 | 5,788 ha | 6,350 ha | -8.9 % | 0.910 |

IoU is the area both maps mark as burned divided by the area either marks. See
[`docs/validation.md`](docs/validation.md) for the largest disagreements and a check against NASA
fire detections.

## Limitations

- Severity uses general USGS dNBR thresholds. They are not calibrated for the vegetation of
  Córdoba, and nothing was checked on the ground.
- dNBR measures change between two dates, so other changes, such as ploughing, also count.
- Only the official perimeter plus 1.2 km is searched, so the comparison with IDECOR is not
  fully independent.

## Contents

- [`processing/`](processing/README.md): Python scripts that reproduce every number and image, and how to add a fire.
- [`web/`](web/README.md): the website, and how to deploy it.
- `data/fires/`: results for each fire.
- [`data/reference/`](data/reference/README.md): third-party data used for the comparison, under its own licences.

## Sources

- Satellite images: contains modified Copernicus Sentinel data 2021-2025, from
  [Earth Search](https://earth-search.aws.element84.com/v1) by Element 84.
- Official perimeters, localities and province outline: Dirección Gestión de Riesgos (Gobierno de
  Córdoba) / [IDECOR](https://www.idecor.gob.ar), CC BY-SA. Outlines are simplified on the website.
- Fire detections: [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/), VIIRS S-NPP 375 m.
- Second figure for Capilla del Monte:
  [CONAE](https://www.argentina.gob.ar/noticias/monitoreo-satelital-de-los-incendios-en-cordoba-y-san-luis).
