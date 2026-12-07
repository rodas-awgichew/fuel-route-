import numpy as np

EARTH_RADIUS_MILES = 3958.7613
MILES_PER_DEG_LAT = EARTH_RADIUS_MILES * np.pi / 180.0


def haversine_miles(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


def cumulative_miles(latlon: np.ndarray) -> np.ndarray:
    """Distance along the polyline at every vertex. latlon is (N, 2) as (lat, lon)."""
    seg = haversine_miles(latlon[:-1, 0], latlon[:-1, 1], latlon[1:, 0], latlon[1:, 1])
    return np.concatenate(([0.0], np.cumsum(seg)))


def decimate_route(latlon: np.ndarray, cum: np.ndarray, spacing_miles: float = 0.25):
    """Keep roughly one vertex per `spacing_miles` (always keeping first and last)."""
    total = cum[-1]
    if total <= spacing_miles or len(latlon) <= 2:
        return latlon, cum
    marks = np.arange(0.0, total, spacing_miles)
    idx = np.searchsorted(cum, marks)
    idx = np.unique(np.concatenate((idx, [len(latlon) - 1])).clip(0, len(latlon) - 1))
    return latlon[idx], cum[idx]


def project_onto_route(route_latlon, route_cum, points_latlon, chunk: int = 256):
    pts = np.asarray(points_latlon, dtype=float).reshape(-1, 2)
    along = np.empty(len(pts))
    offset = np.empty(len(pts))
    r_lat, r_lon = route_latlon[:, 0], route_latlon[:, 1]
    for s in range(0, len(pts), chunk):
        p = pts[s:s + chunk]
        cos_lat = np.cos(np.radians(p[:, 0]))[:, None]
        dy = (p[:, 0][:, None] - r_lat[None, :]) * MILES_PER_DEG_LAT
        dx = (p[:, 1][:, None] - r_lon[None, :]) * MILES_PER_DEG_LAT * cos_lat
        d2 = dx * dx + dy * dy
        k = d2.argmin(axis=1)
        along[s:s + chunk] = route_cum[k]
        offset[s:s + chunk] = np.sqrt(d2[np.arange(len(p)), k])
    return along, offset
