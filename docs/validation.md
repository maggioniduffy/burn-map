# Validation

The burn map is compared with IDECOR's official perimeter and with VIIRS active fire
detections. Nothing in the processing was changed or tuned after the comparison. All figures
come from `data/output/validation.json` (`python -m burnmap.validate`).

## Area

| Source | Burned ha | Ours (42,115.48 ha) minus theirs |
| --- | --- | --- |
| IDECOR, [annual report 2024](https://obs-idecor-mapas-docs.obs.sa-argentina-1.myhuaweicloud.com/m505/informe_anual_de_areas_afectadas_por_incendios_forestales_2024.pdf) | 42,046 | +69 ha (+0.17 %) |
| [CONAE](https://www.argentina.gob.ar/noticias/monitoreo-satelital-de-los-incendios-en-cordoba-y-san-luis), as of 2024-10-03 | 42,030 | +85 ha (+0.20 %) |

Our hectares are measured in the UTM projection (EPSG:32720), which here is 0.03 % smaller
than area on the ground (WGS84 ellipsoid). IDECOR's 42,046 ha matches the ground area of its
polygon (42,046.2 ha; 42,033.2 ha in UTM). On that same basis ours is 42,128.6 ha, so the
like-for-like difference from IDECOR is about +83 ha (+0.20 %). We do not know CONAE's basis.

## Shape, compared with IDECOR

![Agreement map](validation-map.jpg)

Yellow: both maps. Blue: only ours. Pink: only IDECOR. White dots: fire detections more than
1 km from our burn scar. Background: post-fire image (contains modified Copernicus Sentinel
data 2024). Perimeter: Dirección Gestión de Riesgos (Gobierno de Córdoba) / IDECOR, CC BY-SA.

| Measure (20 m grid) | Value |
| --- | --- |
| Burned in both | 41,119 ha |
| Only ours | 996 ha |
| Only IDECOR | 878 ha |
| Intersection over union | 0.956 |
| Our burned area also in IDECOR | 97.6 % |
| IDECOR's area also burned in ours | 97.9 % |

The totals are closer than the shapes: the two kinds of disagreement largely cancel out.

## Why the maps differ

- **Mostly edges.** 84 % of "only ours" and 96 % of "only IDECOR" lie within 40 m of area
  that both maps mark as burned. The largest separate pieces are 16 ha and 26 ha.
- **Weak spectral change.** Half of "only ours" has dNBR below 0.15, close to our 0.10
  threshold. Half of "only IDECOR" has dNBR below 0.07.
- **"Only IDECOR" is mainly below our threshold.** Of its 878 ha, about 12 ha reach dNBR 0.10
  but sit in patches under 2 ha that we drop, about 3 ha are masked, and the rest is under 0.10.

The numbers do not say which map is right in these places.

### Sensitivity to the threshold

This is a sensitivity check, not tuning: the map keeps the USGS value of 0.10.

| dNBR threshold | Burned ha | IoU with IDECOR |
| --- | --- | --- |
| 0.05 | 43,986 | 0.944 |
| 0.08 | 42,784 | 0.956 |
| **0.10** | **42,115** | **0.956** |
| 0.12 | 41,416 | 0.951 |
| 0.15 | 40,165 | 0.934 |
| 0.20 | 36,930 | 0.870 |

dNBR is only computed inside the area of interest, which was itself drawn from this dNBR.

## Fire detections (NASA FIRMS, VIIRS S-NPP 375 m)

2,366 detections fall in the map's bounding box between 2024-09-18 and 2024-10-03. The first
is at 2024-09-19 04:21 UTC.

| Position | Detections |
| --- | --- |
| Inside our burn scar | 79.4 % |
| Within 375 m of it (nominal pixel size) | 98.3 % |
| More than 1 km from it | 14 (0.6 %) |

The 14 distant detections are also outside IDECOR's perimeter:

- **12 north of Capilla del Monte** (near -30.81, -64.55), all from one night overpass,
  2024-09-23 06:26 UTC, 1.0 to 4.1 km from our scar. They have nominal confidence, low fire
  power (1 to 4 MW) and a 0.78 km pixel, twice the nadir size.
- **2 to the south** (near -31.03, -64.48), 2024-09-21 05:23 UTC, about 6.8 km away.

Most of these points are outside the area of interest, so `dnbr.tif` has no data there. In a
separate one-off check (not part of the command) we computed dNBR from the same images within
800 m of the points. In the north, 0.28 of 1,232 ha reach 0.10; in the south, 0.16 of 263 ha.
None of it forms a patch of 2 ha. So the map is not missing a burn there: these are most
likely false or mislocated detections, although we cannot rule out a fire that left no
measurable change.

## How independent is this

- **IDECOR** also worked from Sentinel-2 and Landsat imagery, but with a supervised
  classification instead of a dNBR threshold. It is an independent analysis, not an
  independent sensor, so both maps can share the same blind spots.
- **FIRMS** is an independent sensor, but coarse. It supports where the fire was, not where
  its edges are or how many hectares burned.
- **Neither validates the severity classes.** That needs field data, which we do not have.
