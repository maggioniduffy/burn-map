"""Pure array functions: no network, no files. These are what the tests cover."""

import numpy as np

from . import config


def reflectance(dn, properties):
    """Convert digital numbers to surface reflectance for one STAC item (NaN where DN is 0).

    Since processing baseline 04.00, ESA stores DN = reflectance * 10000 + 1000.
    Earth Search usually removes that +1000 itself and says so in
    ``earthsearch:boa_offset_applied``. The asset metadata (raster:bands offset -0.1)
    still mentions the offset, so it must be ignored or it would be applied twice.
    The 1/10000 scale cancels out in a ratio such as NBR, but an offset does not.
    """
    if "earthsearch:boa_offset_applied" not in properties:
        raise ValueError("item has no earthsearch:boa_offset_applied; offset state unknown")
    offset = 0
    if not properties["earthsearch:boa_offset_applied"]:
        if "s2:processing_baseline" not in properties:
            raise ValueError("item has no s2:processing_baseline; offset state unknown")
        if float(properties["s2:processing_baseline"]) >= 4.0:
            offset = -1000
    result = (dn.astype("float32") + offset) / 10_000
    result[dn == 0] = np.nan
    return result


def nbr(nir, swir):
    """Normalized Burn Ratio. Healthy plants reflect NIR; burnt ground reflects SWIR."""
    total = nir + swir
    out = np.full(total.shape, np.nan, dtype="float32")
    np.divide(nir - swir, total, out=out, where=total != 0)
    return out


def dnbr(nbr_pre, nbr_post):
    """Pre minus post, so that vegetation loss (burning) is positive."""
    return nbr_pre - nbr_post


def scl_mask(scl_pre, scl_post):
    """True where either date is unusable: a change needs two good observations."""
    bad = list(config.MASKED_SCL)
    return np.isin(scl_pre, bad) | np.isin(scl_post, bad)


def classify(values):
    """Severity class per pixel: 0 = unburned or no data, 1..4 = config.CLASSES."""
    classes = np.zeros(values.shape, dtype="uint8")
    for number, (_, _, lower, _) in enumerate(config.CLASSES, start=1):
        # Compare in the array's own precision so a value equal to a threshold stays equal.
        classes[values >= values.dtype.type(lower)] = number
    return classes


def area_ha(pixels):
    return round(int(pixels) * config.PIXEL_HA, 2)


def label_regions(mask, connectivity=8):
    """Connected-component labelling (union-find over horizontal runs of True pixels).

    Returns (labels, sizes): labels is 0 outside the mask and 1..n inside, and
    sizes[i] is the pixel count of label i (sizes[0] is 0).
    """
    reach = 1 if connectivity == 8 else 0  # 8-connectivity also joins diagonal neighbours
    padded = np.zeros((mask.shape[0], mask.shape[1] + 2), dtype="int8")
    padded[:, 1:-1] = mask
    edges = np.diff(padded, axis=1)
    rows, starts = np.nonzero(edges == 1)
    ends = np.nonzero(edges == -1)[1]  # exclusive; same order as starts
    rows, starts, ends = rows.tolist(), starts.tolist(), ends.tolist()

    parent = list(range(len(rows)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    previous, current, row = [], [], -1
    for i, (r, start, end) in enumerate(zip(rows, starts, ends)):
        if r != row:
            previous = current if r == row + 1 else []
            current, row, first = [], r, 0
        # Runs are sorted, so runs above that end before this one can be skipped for good.
        while first < len(previous) and ends[previous[first]] + reach <= start:
            first += 1
        j = first
        while j < len(previous) and starts[previous[j]] < end + reach:
            parent[find(previous[j])] = find(i)
            j += 1
        current.append(i)

    labels = np.zeros(mask.shape, dtype="int32")
    numbers, sizes = {}, [0]
    for i, (r, start, end) in enumerate(zip(rows, starts, ends)):
        root = find(i)
        number = numbers.setdefault(root, len(sizes))
        if number == len(sizes):
            sizes.append(0)
        sizes[number] += end - start
        labels[r, start:end] = number
    return labels, np.array(sizes)


def drop_small_patches(burned, min_pixels=config.MIN_PATCH_PIXELS):
    """Remove burned patches under min_pixels. Never turns an unburned pixel into burned."""
    labels, sizes = label_regions(burned, connectivity=8)
    return (sizes >= min_pixels)[labels]


def enclosed_by(burned, inside):
    """Unburned pixels of the AOI that are completely surrounded by burn scar.

    A region is enclosed when it does not reach the AOI edge. Background uses
    4-connectivity, the complement of the 8-connected scar.
    """
    padded = np.pad(inside, 1)
    edge = inside & ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])
    labels, sizes = label_regions(inside & ~burned, connectivity=4)
    open_region = np.zeros(len(sizes), dtype=bool)
    open_region[labels[edge]] = True
    open_region[0] = True
    return ~open_region[labels]
