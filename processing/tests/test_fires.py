"""Offline tests of the fire loader, the AOI rule, the image box and the overview paths."""

import json
import tempfile
import unittest
from pathlib import Path

import geopandas as gpd
import shapely

from burnmap import config, fires, localities, overview

SLUGS = ["ambul-2022", "caminiaga-2021", "capilla-del-monte-2024",
         "quebrada-del-condorito-2025", "villa-carlos-paz-2023", "villa-yacanto-2024"]


def square(x, y, side):
    return shapely.box(x, y, x + side, y + side)


def definition(**changes):
    data = {
        "slug": "test-2024", "name": "Test", "place": "Test", "department": "Punilla",
        "start_date": "2024-09-19", "main_cover": {"label": "Shrubland", "percent": 50},
        "images": {"pre": ["S2B_20JLL_20240918_0_L2A"], "post": ["S2A_20JLL_20241003_0_L2A"]},
        "idecor": {"year": 2024, "select": {"id_sicc": "1"}}, "published": {},
    }
    return data | changes


class LoaderTests(unittest.TestCase):
    def load(self, data, slug="test-2024"):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / f"{slug}.json").write_text(json.dumps(data))
            return fires.load(slug, Path(directory))

    def test_the_six_fires_load(self):
        self.assertEqual(fires.slugs(), SLUGS)
        for slug in SLUGS:
            fire = fires.load(slug)
            self.assertEqual(fire.published["idecor"]["ha"] > 0, True)
            self.assertIn(fire.image_dates["pre"], fire.limitations()[2])
            self.assertIn(fire.image_dates["post"], fire.limitations()[2])

    def test_image_dates_come_from_the_item_ids(self):
        self.assertEqual(self.load(definition()).image_dates,
                         {"pre": "2024-09-18", "post": "2024-10-03"})

    def test_bad_definitions_raise(self):
        mixed = {"pre": ["S2B_20JLL_20240918_0_L2A", "S2B_20JLM_20240913_0_L2A"],
                 "post": ["S2A_20JLL_20241003_0_L2A"]}
        backwards = {"pre": ["S2A_20JLL_20241003_0_L2A"], "post": ["S2B_20JLL_20240918_0_L2A"]}
        for data in (definition(slug="other"), definition(images=mixed),
                     definition(images=backwards),
                     {k: v for k, v in definition().items() if k != "idecor"}):
            with self.assertRaises(ValueError):
                self.load(data)
        with self.assertRaises(ValueError):
            fires.load("no-such-fire")


class AoiTests(unittest.TestCase):
    def test_holes_are_filled_and_the_outline_buffered(self):
        ring = square(0, 0, 10_000).difference(square(3000, 3000, 4000))
        aoi = fires.aoi_from_perimeter(ring)
        self.assertEqual(len(aoi.interiors), 0)
        self.assertTrue(aoi.covers(shapely.Point(5000, 5000)))
        self.assertEqual(aoi.bounds, (-1200, -1200, 11_200, 11_200))

    def test_a_gap_closed_by_the_buffer_is_filled_too(self):
        # A ring open through a 1 km slit: the buffer closes the slit and encloses the middle.
        ring = square(0, 0, 10_000).difference(square(2000, 2000, 6000))
        ring = ring.difference(shapely.box(4500, 0, 5500, 2000))
        aoi = fires.aoi_from_perimeter(ring)
        self.assertEqual(aoi.geom_type, "Polygon")
        self.assertEqual(len(aoi.interiors), 0)

    def test_parts_far_apart_stay_separate(self):
        both = shapely.union_all([square(0, 0, 1000), square(10_000, 0, 1000)])
        self.assertEqual(fires.aoi_from_perimeter(both).geom_type, "MultiPolygon")

    def test_box_is_rounded_outward(self):
        aoi = gpd.GeoSeries([shapely.box(-64.5051, -31.2049, -64.4012, -31.1051)],
                            crs="EPSG:4326").to_crs(config.CRS).iloc[0]
        west, south, east, north = fires.bbox_from_aoi(aoi)
        self.assertEqual((west, east), (-64.51, -64.4))
        self.assertEqual((south, north), (-31.21, -31.1))


class OverviewPathTests(unittest.TestCase):
    def test_origin_is_top_left_and_y_points_down(self):
        path = overview.svg_path(square(1000, 2000, 500), left=1000, top=2500, unit=100)
        self.assertEqual(path, "M5 5L5 0L0 0L0 5Z")

    def test_holes_are_separate_subpaths(self):
        ring = square(0, 0, 1000).difference(square(200, 200, 100))
        path = overview.svg_path(ring, left=0, top=1000, unit=100)
        self.assertEqual((path.count("M"), path.count("Z")), (2, 2))

    def test_rings_that_collapse_after_rounding_are_left_out(self):
        self.assertEqual(overview.svg_path(square(0, 0, 1), left=0, top=1, unit=1000), "")

    def test_small_parts_and_holes_are_removed_but_never_the_largest(self):
        big = square(0, 0, 1000).difference(square(100, 100, 50))
        both = shapely.union_all([big, square(5000, 0, 100)])
        kept = overview.simplify(both, 1, 4)
        self.assertEqual(len(kept.geoms), 1)
        self.assertEqual(len(kept.geoms[0].interiors), 0)
        self.assertEqual(len(overview.simplify(square(0, 0, 10), 1, 4).geoms), 1)


class LocalityTests(unittest.TestCase):
    def place(self, name, tipo, lon, lat, distance=0):
        return {"name": name, "tipo": tipo, "lon": lon, "lat": lat, "distance_m": distance}

    def test_own_place_first_then_rank_and_separation(self):
        chosen = localities.choose([
            self.place("HAMLET", None, 0.2, 0.2),
            self.place("BIG TOWN", "Municipio", 0.8, 0.8, 9000),
            self.place("NEXT DOOR", "Comuna", 0.81, 0.81),
            self.place("VILLA DE LAS ROSAS", "Comuna", 0.5, 0.5),
            self.place("OUTSIDE", "Municipio", 1.5, 0.5),
        ], "Villa de las Rosas", (0, 0, 1, 1))
        self.assertEqual([c["name"] for c in chosen], ["Villa de las Rosas", "Big Town", "Hamlet"])


if __name__ == "__main__":
    unittest.main()
