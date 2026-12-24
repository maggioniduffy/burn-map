# Validation

Each burn map is compared with IDECOR's official perimeter and with VIIRS active fire
detections (NASA FIRMS). The method and thresholds are the same for all six fires, and nothing
was tuned to approach the official figures. Numbers come from
`data/fires/<slug>/validation.json` (`python -m burnmap.validate --all`).

## Summary

| Fire | Ours ha | IDECOR ha | Difference | IoU | Masked ha | Detections in area of interest | Within 375 m of our scar |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [Caminiaga 2021](../data/fires/caminiaga-2021/agreement.jpg) | 40,595 | 38,927 | +4.3 % | 0.942 | 2 | 1,235 | 100 % |
| [Ambul 2022](../data/fires/ambul-2022/agreement.jpg) | 7,477 | 7,058 | +5.9 % | 0.937 | 0 | 412 | 100 % |
| [Villa Carlos Paz 2023](../data/fires/villa-carlos-paz-2023/agreement.jpg) | 3,747 | 3,714 | +0.9 % | 0.974 | 0 | 182 | 100 % |
| [Villa Yacanto 2024](../data/fires/villa-yacanto-2024/agreement.jpg) | 10,142 | 10,644 | -4.7 % | 0.929 | 1 | 416 | 97.4 % |
| [Capilla del Monte 2024](../data/fires/capilla-del-monte-2024/agreement.jpg) | 42,115 | 42,046 | +0.2 % | 0.956 | 68 | 2,353 | 98.8 % |
| [Quebrada del Condorito 2025](../data/fires/quebrada-del-condorito-2025/agreement.jpg) | 5,788 | 6,350 | -8.9 % | 0.909 | 136 | 374 | 100 % |

IoU is the area both maps mark as burned divided by the area either marks. CONAE also published
a figure for Capilla del Monte, [42,030 ha on 2024-10-03](https://www.argentina.gob.ar/noticias/monitoreo-satelital-de-los-incendios-en-cordoba-y-san-luis)
(ours +0.2 %). IDECOR's figures are those of its burned area layers
([idecor.gob.ar](https://www.idecor.gob.ar)); for Capilla also the
[2024 annual report](https://obs-idecor-mapas-docs.obs.sa-argentina-1.myhuaweicloud.com/m505/informe_anual_de_areas_afectadas_por_incendios_forestales_2024.pdf).

![Agreement map for Capilla del Monte](../data/fires/capilla-del-monte-2024/agreement.jpg)

Yellow: both maps. Blue: only ours. Pink: only IDECOR. White dots: fire detections more than
1 km from our scar. Background: post-fire image (contains modified Copernicus Sentinel data).
Perimeter: Dirección Gestión de Riesgos (Gobierno de Córdoba) / IDECOR, CC BY-SA.

## The largest disagreements

In all six fires most of the disagreement is thin: between 76 % and 99 % of each one-sided area
lies within 40 m of ground that both maps mark. No other fire in IDECOR's layers that overlaps
an area of interest is dated between that fire's two images.

- **Condorito, 564 ha only in IDECOR.** Half of it has dNBR below 0.065, under our 0.10
  threshold; 0.3 ha is masked by cloud. A likely reason is that sparse rocky vegetation changes
  little when it burns, but we have not tested that. At a threshold of 0.05 the total would be
  6,224 ha and IoU 0.960.
- **Ambul, 451 ha only ours.** Weak but above the threshold: median dNBR 0.17. The largest
  separate piece is 6.8 ha, and 90 % is within 40 m of agreed ground.
- **Caminiaga, 2,051 ha only ours.** Median dNBR 0.14, largest piece 31 ha, 86 % within 40 m of
  agreed ground. At a threshold of 0.15 the total would be 37,789 ha, below IDECOR's.
- **Villa Yacanto, 633 ha only in IDECOR.** Median dNBR 0.07, under our threshold. We use the
  image of 2024-09-20. The one of 2024-09-15 agrees better (10,352 ha, IoU 0.951) but has a
  cloud and a dark plume next to the fire that the scene classification does not mask, so we
  chose the clean image rather than the closer number.
- **Capilla del Monte.** The totals are nearly equal because 996 ha only ours and 878 ha only
  IDECOR largely cancel.

The numbers do not say which map is right in these places.

## Sensitivity to the threshold

A sensitivity check, not tuning: every map keeps the USGS value of 0.10. Burned hectares:

| dNBR threshold | Caminiaga | Ambul | Carlos Paz | Yacanto | Capilla | Condorito |
| --- | --- | --- | --- | --- | --- | --- |
| 0.08 | 41,431 | 7,584 | 3,797 | 10,438 | 42,784 | 5,968 |
| **0.10** | **40,595** | **7,477** | **3,747** | **10,142** | **42,115** | **5,788** |
| 0.12 | 39,625 | 7,379 | 3,691 | 9,849 | 41,416 | 5,587 |
| IDECOR | 38,927 | 7,058 | 3,714 | 10,644 | 42,046 | 6,350 |

No single threshold would match IDECOR for all six.

## Fire detections

The image box is large and can contain other fires, so the table counts detections inside the
area of interest. Some detections lie more than 1 km from our scar: 12 for Capilla del Monte
and 1 for Villa Yacanto. We have not determined whether they are other fires,
false or mislocated detections, or burns that left no measurable change.

## How independent is this

- **The area of interest comes from IDECOR** (official perimeter plus 1.2 km). Ground burned
  farther out would not be measured, so agreement is not a fully independent test.
- **IDECOR's maps also come from satellite imagery.** For its 2024 report it used a supervised
  classification of Sentinel-2 and Landsat images; we have not checked the method for other
  years. The two maps can share blind spots.
- **FIRMS** is an independent sensor, but coarse. It supports where the fire was, not where its
  edges are or how many hectares burned.
- **Nothing here validates the severity classes.** That needs field data, which we do not have.
