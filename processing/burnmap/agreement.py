"""Pure functions to compare burn maps and points: no network, no files."""

import numpy as np

from . import science


def agreement(ours, reference):
    """Pixel counts and overlap ratios of two boolean maps on the same grid."""
    both = int((ours & reference).sum())
    only_ours = int((ours & ~reference).sum())
    only_reference = int((reference & ~ours).sum())

    def ratio(total):
        return both / total if total else None

    return {
        "both": both,
        "only_ours": only_ours,
        "only_reference": only_reference,
        "iou": ratio(both + only_ours + only_reference),
        "share_of_ours_in_reference": ratio(both + only_ours),
        "share_of_reference_in_ours": ratio(both + only_reference),
    }


def dilate(mask, radius):
    """Pixels whose centre is within `radius` pixels (Euclidean) of a True pixel's centre."""
    reach = int(radius)
    padded = np.pad(mask, reach)
    out = np.zeros_like(mask)
    rows, cols = mask.shape
    for dr in range(-reach, reach + 1):
        for dc in range(-reach, reach + 1):
            if dr * dr + dc * dc <= radius * radius:
                out |= padded[reach + dr:reach + dr + rows, reach + dc:reach + dc + cols]
    return out


def near_share(selected, target, radius):
    """Share of the selected pixels lying within `radius` pixels of the target area."""
    total = int(selected.sum())
    return int((selected & dilate(target, radius)).sum()) / total if total else None


def largest_pieces(mask, count):
    """Pixel counts of the largest 8-connected regions, biggest first."""
    _, sizes = science.label_regions(mask, connectivity=8)
    return sorted((int(s) for s in sizes[1:]), reverse=True)[:count]


def distance_to_area(xs, ys, mask, transform):
    """Distance from each point to the nearest True pixel (its square), 0 if inside it.

    Coordinates are in the units of the north-up `transform`. An empty mask gives inf.
    """
    padded = np.pad(mask, 1)
    interior = padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:]
    # From outside, the nearest pixel is always on the edge of the area.
    rows, cols = np.nonzero(mask & ~interior)
    half_x, half_y = transform.a / 2, -transform.e / 2
    centre_x = transform.c + (cols + 0.5) * transform.a
    centre_y = transform.f + (rows + 0.5) * transform.e

    out = np.full(len(xs), np.inf)
    for i, (x, y) in enumerate(zip(xs, ys)):
        col = int(np.floor((x - transform.c) / transform.a))
        row = int(np.floor((y - transform.f) / transform.e))
        if 0 <= row < mask.shape[0] and 0 <= col < mask.shape[1] and mask[row, col]:
            out[i] = 0.0
        elif len(rows):
            dx = np.maximum(np.abs(centre_x - x) - half_x, 0)
            dy = np.maximum(np.abs(centre_y - y) - half_y, 0)
            out[i] = np.sqrt((dx * dx + dy * dy).min())
    return out
