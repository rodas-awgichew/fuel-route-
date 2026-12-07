"""One HTTP call to a free routing API returns the whole route. Providers are interchangeable."""
from dataclasses import dataclass

import numpy as np
import requests
from django.conf import settings

METERS_PER_MILE = 1609.344


class RoutingError(Exception):
    pass


@dataclass
class RouteResult:
    latlon: np.ndarray          
    distance_miles: float
    duration_hours: float | None
    provider: str


def _from_lonlat(coords) -> np.ndarray:
    arr = np.asarray([(c[1], c[0]) for c in coords], dtype=float)
    if len(arr) < 2:
        raise RoutingError("Routing provider returned an empty geometry.")
    return arr


def _ors(start, finish) -> RouteResult:
    if not settings.ORS_API_KEY:
        raise RoutingError("ORS_API_KEY is not set (or set ROUTING_PROVIDER=osrm).")
    url = f"{settings.ORS_BASE_URL}/v2/directions/driving-car/geojson"
    body = {"coordinates": [[start[1], start[0]], [finish[1], finish[0]]], "instructions": False}
    r = requests.post(url, json=body, headers={"Authorization": settings.ORS_API_KEY},
                      timeout=settings.HTTP_TIMEOUT_SECONDS)
    if r.status_code != 200:
        raise RoutingError(f"OpenRouteService error {r.status_code}: {r.text[:300]}")
    feat = r.json()["features"][0]
    summary = feat["properties"]["summary"]
    return RouteResult(_from_lonlat(feat["geometry"]["coordinates"]), summary["distance"] / METERS_PER_MILE,
                       summary["duration"] / 3600, "openrouteservice")


def _osrm(start, finish) -> RouteResult:
    url = (f"{settings.OSRM_BASE_URL}/route/v1/driving/{start[1]},{start[0]};{finish[1]},{finish[0]}"
           "?overview=full&geometries=geojson&steps=false")
    r = requests.get(url, headers={"User-Agent": settings.HTTP_USER_AGENT}, timeout=settings.HTTP_TIMEOUT_SECONDS)
    if r.status_code != 200:
        raise RoutingError(f"OSRM error {r.status_code}: {r.text[:300]}")
    data = r.json()
    if data.get("code") != "Ok":
        raise RoutingError(f"OSRM could not route: {data.get('message') or data.get('code')}")
    route = data["routes"][0]
    return RouteResult(_from_lonlat(route["geometry"]["coordinates"]), route["distance"] / METERS_PER_MILE,
                       route["duration"] / 3600, "osrm")


def get_route(start: tuple[float, float], finish: tuple[float, float]) -> RouteResult:
    """start/finish are (lat, lon). Exactly one HTTP request."""
    try:
        return {"ors": _ors, "osrm": _osrm}[settings.ROUTING_PROVIDER](start, finish)
    except requests.RequestException as exc:
        raise RoutingError(f"Routing service unreachable: {exc}") from exc
    except KeyError as exc:
        raise RoutingError(f"Unknown ROUTING_PROVIDER '{settings.ROUTING_PROVIDER}'.") from exc
