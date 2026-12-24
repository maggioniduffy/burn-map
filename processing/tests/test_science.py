"""Offline tests of the pure array functions."""

import unittest

import numpy as np

from burnmap import config, science


def offset_properties(applied, baseline="05.11"):
    return {"earthsearch:boa_offset_applied": applied, "s2:processing_baseline": baseline}


def floats(*values):
    return np.array(values, dtype="float32")


class NbrTests(unittest.TestCase):
    def test_known_value(self):
        self.assertAlmostEqual(float(science.nbr(floats(0.3), floats(0.1))[0]), 0.5, places=6)

    def test_zero_denominator_and_nodata_are_nan(self):
        result = science.nbr(floats(0.0, 0.1, np.nan), floats(0.0, -0.1, 0.2))
        self.assertTrue(np.isnan(result).all())

    def test_dnbr_is_positive_when_vegetation_burns(self):
        healthy = science.nbr(floats(0.30), floats(0.10))
        burnt = science.nbr(floats(0.12), floats(0.25))
        self.assertGreater(float(science.dnbr(healthy, burnt)[0]), 0)
        self.assertLess(float(science.dnbr(burnt, healthy)[0]), 0)


class OffsetTests(unittest.TestCase):
    dn = np.array([0, 3000], dtype="uint16")

    def check(self, properties, expected):
        result = science.reflectance(self.dn, properties)
        self.assertTrue(np.isnan(result[0]), "DN 0 is nodata")
        self.assertAlmostEqual(float(result[1]), expected, places=6)

    def test_already_applied_is_only_scaled(self):
        self.check(offset_properties(True), 0.3)

    def test_not_applied_new_baseline_subtracts_1000(self):
        self.check(offset_properties(False, "04.00"), 0.2)
        self.check(offset_properties(False, "05.11"), 0.2)

    def test_not_applied_old_baseline_is_only_scaled(self):
        self.check(offset_properties(False, "03.01"), 0.3)

    def test_missing_property_raises(self):
        with self.assertRaises(ValueError):
            science.reflectance(self.dn, {"s2:processing_baseline": "05.11"})
        with self.assertRaises(ValueError):
            science.reflectance(self.dn, {"earthsearch:boa_offset_applied": False})

    def test_applying_the_offset_twice_changes_nbr(self):
        nir, swir = np.array([3000], dtype="uint16"), np.array([2000], dtype="uint16")
        once = science.nbr(*(science.reflectance(b, offset_properties(True)) for b in (nir, swir)))
        twice = science.nbr(*(science.reflectance(b, offset_properties(False)) for b in (nir, swir)))
        self.assertAlmostEqual(float(once[0]), 0.2, places=6)
        self.assertAlmostEqual(float(twice[0]), 1 / 3, places=6)


class ClassTests(unittest.TestCase):
    def test_boundaries_are_inclusive_below(self):
        for dtype in ("float32", "float64"):
            values = np.array([0.10, 0.27, 0.44, 0.66], dtype=dtype)
            self.assertEqual(science.classify(values).tolist(), [1, 2, 3, 4])
            below = np.nextafter(values, values.dtype.type(0))
            self.assertEqual(science.classify(below).tolist(), [0, 1, 2, 3])

    def test_nodata_and_regrowth_are_unburned(self):
        self.assertEqual(science.classify(floats(np.nan, -0.5, 0.0, 1.3)).tolist(), [0, 0, 0, 4])


class AreaTests(unittest.TestCase):
    def test_known_pixel_count(self):
        self.assertEqual(science.area_ha(1), 0.04)
        self.assertEqual(science.area_ha(50), 2.0)
        self.assertEqual(science.area_ha(250_000), 10_000.0)


class PatchTests(unittest.TestCase):
    def test_49_pixels_dropped_50_kept(self):
        mask = np.zeros((5, 60), dtype=bool)
        mask[0, :49] = True
        mask[3, :50] = True
        result = science.drop_small_patches(mask)
        self.assertFalse(result[0].any())
        self.assertEqual(int(result[3].sum()), 50)

    def test_diagonal_pixels_are_connected(self):
        mask = np.eye(50, dtype=bool)
        self.assertEqual(int(science.drop_small_patches(mask).sum()), 50)
        self.assertEqual(int(science.drop_small_patches(mask[:, ::-1]).sum()), 50)

    def test_small_unburned_holes_stay_unburned(self):
        mask = np.ones((20, 20), dtype=bool)
        mask[5, 5] = mask[10:12, 10:12] = False
        np.testing.assert_array_equal(science.drop_small_patches(mask), mask)

    def test_branches_that_join_lower_down_are_one_patch(self):
        mask = np.zeros((4, 9), dtype=bool)
        mask[:, [0, 4, 8]] = True
        mask[3, :] = True
        labels, sizes = science.label_regions(mask)
        self.assertEqual(sizes.tolist(), [0, int(mask.sum())])
        self.assertEqual(set(labels[mask].tolist()), {1})

    def test_small_island_inside_a_small_hole_is_still_dropped(self):
        mask = np.ones((20, 20), dtype=bool)
        mask[5:10, 5:10] = False
        mask[7, 7] = True
        self.assertFalse(science.drop_small_patches(mask)[7, 7])

    def test_enclosed_means_cut_off_from_the_aoi_edge(self):
        inside = np.ones((7, 7), dtype=bool)
        burned = np.zeros((7, 7), dtype=bool)
        burned[1:6, 1:6] = True
        burned[2:5, 2:5] = False
        enclosed = science.enclosed_by(burned, inside)
        self.assertEqual(int(enclosed.sum()), 9)
        self.assertTrue(enclosed[3, 3])
        self.assertFalse(enclosed[0, 0])


class MaskTests(unittest.TestCase):
    def test_either_date_masks_the_pixel(self):
        pre = np.array([4, 9, 4, 6, 5], dtype="uint8")
        post = np.array([5, 4, 3, 4, 2], dtype="uint8")
        self.assertEqual(science.scl_mask(pre, post).tolist(), [False, True, True, True, False])

    def test_every_listed_class_is_masked(self):
        classes = np.arange(12, dtype="uint8")
        clear = np.full(12, 4, dtype="uint8")
        expected = [c in (0, 1, 3, 6, 8, 9, 10, 11) for c in range(12)]
        self.assertEqual(science.scl_mask(classes, clear).tolist(), expected)
        self.assertEqual(science.scl_mask(clear, classes).tolist(), expected)
        self.assertEqual(sorted(config.MASKED_SCL), [0, 1, 3, 6, 8, 9, 10, 11])


if __name__ == "__main__":
    unittest.main()
