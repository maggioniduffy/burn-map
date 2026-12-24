"""Choose the few place names shown on a fire's map, from IDECOR's official points."""

import math

LIMIT = 5
# Official type decides which place is "best known"; unnamed types are hamlets and sites.
RANK = {"Cabecera": 0, "Municipio": 0, "Comuna": 1}
SMALL_WORDS = {"de", "del", "y", "el", "la", "las", "los"}


def title(name):
    words = name.strip().lower().split()
    return " ".join(w if i and w in SMALL_WORDS else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


def choose(candidates, place, bbox):
    """At most LIMIT well separated places.

    `candidates` are dicts with name, tipo, lon, lat and distance_m (to the fire perimeter).
    Order of preference: the fire's own place, then official rank, then closeness to the scar.
    """
    west, south, east, north = bbox
    scale = math.cos(math.radians((south + north) / 2))
    # Keep labels off the very edge of the picture and apart from each other.
    inset_x, inset_y = 0.04 * (east - west), 0.04 * (north - south)
    separation = 0.15 * math.hypot((east - west) * scale, north - south)

    def preference(c):
        return (title(c["name"]) != place, RANK.get(c["tipo"], 2), c["distance_m"], c["name"])

    chosen = []
    for c in sorted(candidates, key=preference):
        if not (west + inset_x <= c["lon"] <= east - inset_x
                and south + inset_y <= c["lat"] <= north - inset_y):
            continue
        if any(math.hypot((c["lon"] - o["lon"]) * scale, c["lat"] - o["lat"]) < separation
               for o in chosen):
            continue
        chosen.append(c)
        if len(chosen) == LIMIT:
            break
    return [{"name": title(c["name"]), "lon": round(c["lon"], 5), "lat": round(c["lat"], 5)}
            for c in chosen]
