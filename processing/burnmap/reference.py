"""Download the third-party reference data (IDECOR WFS, NASA FIRMS). Only --refresh uses this."""

import csv
import functools
import io
import json
import urllib.parse
import urllib.request

import geopandas as gpd
import shapely
from shapely.geometry import mapping, shape

from . import config, fires

WFS_URL = "https://idecor-ws.mapascordoba.gob.ar/geoserver/idecor/wfs"
FIRMS_URL = ("https://firms.modaps.eosdis.nasa.gov/data/country/viirs-snpp/{year}/"
             "viirs-snpp_{year}_Argentina.csv")
LAYER_YEARS = range(2021, 2027)  # every burned area layer the service lists
TIMEOUT = 300


def download(url):
    with urllib.request.urlopen(url, timeout=TIMEOUT) as response:
        return response.read()


def features(layer, cql=None, crs="EPSG:4326"):
    query = {"service": "WFS", "version": "2.0.0", "request": "GetFeature",
             "typeNames": f"idecor:{layer}", "outputFormat": "application/json", "srsName": crs}
    if cql:
        query["CQL_FILTER"] = cql
    return json.loads(download(WFS_URL + "?" + urllib.parse.urlencode(query)))["features"]


def _inside_box(bounds):
    west, south, east, north = bounds
    return f"BBOX(geom,{west},{south},{east},{north},'EPSG:4326')"


def _rounded(coordinates):
    if isinstance(coordinates, (int, float)):
        return round(coordinates, 6)
    return [_rounded(c) for c in coordinates]


def geojson_geometry(geometry):
    out = mapping(geometry)
    out["coordinates"] = _rounded(out["coordinates"])
    return out


def write_collection(path, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    collection = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": properties, "geometry": geometry}
        for properties, geometry in items]}
    path.write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + "\n",
                    encoding="utf-8")


def refresh_perimeter(fire):
    cql = " AND ".join(f"{key}={value!r}" for key, value in fire.idecor["select"].items())
    layer = f"area_quemada_{fire.idecor['year']}"
    found = features(layer, cql, crs=config.CRS)
    if len(found) != 1:
        raise RuntimeError(f"{fire.slug}: expected one IDECOR feature for {cql}, got {len(found)}")
    properties = found[0]["properties"]
    published = fire.published["idecor"]["ha"]
    if round(properties["area_deteccion"]) != published:
        raise RuntimeError(f"{fire.slug}: layer says {properties['area_deteccion']} ha, "
                           f"fire file says {published}")
    frame = gpd.GeoDataFrame.from_features(found, crs=config.CRS).to_crs("EPSG:4326")
    write_collection(fire.perimeter_path, [(properties, geojson_geometry(frame.geometry.iloc[0]))])


def refresh_neighbours(fire):
    """Other IDECOR fires, from any year layer, that overlap the AOI. Clipped to it."""
    aoi = fires.aoi_from_perimeter(fire.perimeter())
    aoi_lonlat = gpd.GeoSeries([aoi], crs=config.CRS).to_crs("EPSG:4326").iloc[0]
    target = gpd.read_file(fire.perimeter_path).geometry.iloc[0]
    kept = []
    for year in LAYER_YEARS:
        for feature in features(f"area_quemada_{year}", _inside_box(aoi_lonlat.bounds)):
            geometry = shapely.make_valid(shape(feature["geometry"]))
            same = (year == fire.idecor["year"]
                    and geometry.symmetric_difference(target).area < 0.01 * target.area)
            if same:
                continue
            overlap = shapely.union_all([
                p for p in shapely.get_parts(geometry.intersection(aoi_lonlat))
                if p.geom_type in ("Polygon", "MultiPolygon")])
            if overlap.is_empty:
                continue
            properties = feature["properties"]
            kept.append((
                {"layer_year": year,
                 "date": str(properties.get("fecha_deteccion"))[:10],
                 "locality": properties.get("localidad_proxima"),
                 "idecor_ha": properties.get("area_deteccion")},
                geojson_geometry(overlap)))
    kept.sort(key=lambda k: (k[0]["layer_year"], k[0]["date"], json.dumps(k[1])))
    write_collection(fire.neighbours_path, kept)


def refresh_localities(fire):
    bbox = fires.bbox_from_aoi(fires.aoi_from_perimeter(fire.perimeter()))
    kept = []
    for feature in features("localidad_punto", _inside_box(bbox)):
        point = shape(feature["geometry"])
        point = shapely.get_parts(point)[0]
        properties = feature["properties"]
        kept.append(({"localidad": properties["localidad"], "tipo": properties["tipo"]},
                     geojson_geometry(point)))
    kept.sort(key=lambda k: (k[0]["localidad"], k[1]["coordinates"]))
    write_collection(fire.localities_path, kept)


@functools.cache
def _firms_year(year):
    return download(FIRMS_URL.format(year=year)).decode("utf-8").splitlines()


def refresh_hotspots(fire):
    """FIRMS detections inside the image box between the two image dates."""
    dates = fire.image_dates
    if dates["pre"][:4] != dates["post"][:4]:
        raise RuntimeError("image dates in two calendar years are not supported")
    lines = _firms_year(dates["pre"][:4])
    west, south, east, north = fires.bbox_from_aoi(fires.aoi_from_perimeter(fire.perimeter()))
    kept = [lines[0]]
    for line, row in zip(lines[1:], csv.DictReader(io.StringIO("\n".join(lines)))):
        if (dates["pre"] <= row["acq_date"] <= dates["post"]
                and west <= float(row["longitude"]) <= east
                and south <= float(row["latitude"]) <= north):
            kept.append(line)
    fire.hotspots_path.parent.mkdir(parents=True, exist_ok=True)
    fire.hotspots_path.write_text("\n".join(kept) + "\n", encoding="utf-8")


def refresh(fire):
    print(f"{fire.slug}: downloading reference data...", flush=True)
    refresh_perimeter(fire)  # first: the AOI and image box come from it
    refresh_neighbours(fire)
    refresh_localities(fire)
    refresh_hotspots(fire)
