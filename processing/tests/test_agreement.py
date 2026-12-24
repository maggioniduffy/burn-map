"""Offline tests of the map comparison functions."""

import unittest

import numpy as np
from rasterio.transform import from_origin

from burnmap import agreement


def pixels(*rows):
    return np.array([[c == "#" for c in row] for row in rows])


class AgreementTests(unittest.TestCase):
    def test_counts_and_ratios(self):
        result = agreement.agreement(pixels("###.."), pixels(".###."))
        self.assertEqual((result["both"], result["only_ours"], result["only_reference"]), (2, 1, 1))
        self.assertEqual(result["iou"], 0.5)
        self.assertAlmostEqual(result["share_of_ours_in_reference"], 2 / 3)
        self.assertAlmostEqual(result["share_of_reference_in_ours"], 2 / 3)

    def test_ratios_are_not_symmetric(self):
        result = agreement.agreement(pixels("#..."), pixels("####"))
        self.assertEqual(result["share_of_ours_in_reference"], 1.0)
        self.assertEqual(result["share_of_reference_in_ours"], 0.25)

    def test_empty_maps_have_no_ratio(self):
        result = agreement.agreement(pixels("..."), pixels("..."))
        self.assertIsNone(result["iou"])
        self.assertIsNone(result["share_of_ours_in_reference"])


class NearBoundaryTests(unittest.TestCase):
    def test_dilation_is_a_euclidean_disk(self):
        mask = np.zeros((7, 7), dtype=bool)
        mask[3, 3] = True
        grown = agreement.dilate(mask, 2)
        self.assertEqual(int(grown.sum()), 13)
        self.assertTrue(grown[3, 5])
        self.assertFalse(grown[5, 5])

    def test_dilation_does_not_wrap_around_the_edges(self):
        np.testing.assert_array_equal(agreement.dilate(pixels("#....."), 2), pixels("###..."))

    def test_share_within_two_pixels(self):
        agreed = pixels("##......")
        selected = pixels("..####..")
        self.assertEqual(agreement.near_share(selected, agreed, 2), 0.5)

    def test_share_of_an_empty_set_is_none(self):
        self.assertIsNone(agreement.near_share(pixels("..."), pixels("#.."), 2))


class PieceTests(unittest.TestCase):
    def test_largest_first(self):
        mask = pixels("##.#.###")
        self.assertEqual(agreement.largest_pieces(mask, 2), [3, 2])


class DistanceTests(unittest.TestCase):
    # 20 m pixels, upper left corner at (1000, 2000). The one True pixel is x 1020-1040, y 1960-1980.
    transform = from_origin(1000, 2000, 20, 20)
    mask = pixels("...", ".#.", "...")

    def distances(self, *points):
        xs, ys = zip(*points)
        return agreement.distance_to_area(xs, ys, self.mask, self.transform).tolist()

    def test_inside_is_zero(self):
        self.assertEqual(self.distances((1021, 1961), (1039, 1979)), [0.0, 0.0])

    def test_distance_is_to_the_pixel_edge_not_its_centre(self):
        self.assertEqual(self.distances((1140, 1970)), [100.0])
        self.assertEqual(self.distances((1070, 2020)), [50.0])  # 30 east and 40 north of a corner

    def test_interior_pixels_count_as_inside(self):
        mask = np.ones((5, 5), dtype=bool)
        result = agreement.distance_to_area([1050, 1110], [1950, 1950], mask, self.transform)
        self.assertEqual(result.tolist(), [0.0, 10.0])

    def test_empty_area_is_infinitely_far(self):
        result = agreement.distance_to_area([1000], [2000], np.zeros((2, 2), bool), self.transform)
        self.assertTrue(np.isinf(result[0]))


if __name__ == "__main__":
    unittest.main()
