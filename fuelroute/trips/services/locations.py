import re
from dataclasses import dataclass

import requests
from django.conf import settings

from stations.geocoding import normalize_place_name
from stations.models import Place

LATLNG = re.compile(r"^\s*(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$")
CITY_ST = re.compile(r"^\s*(?P<city>[^,]+?)\s*,\s*(?P<state>[A-Za-z]{2})\s*(?:,\s*(?:USA|US|United States))?\s*$", re.I)
LAT_RANGE, LON_RANGE = (24.3, 49.6), (-125.1, -66.5)


class LocationNotFound(Exception):
    pass


@dataclass
class Location:
    lat: float
    lon: float
    label: str
    external_calls: int = 0


def _check_usa(lat, lon, original):
    if not (LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
        raise LocationNotFound(f"'{original}' is outside the contiguous USA.")


def resolve_location(text: str) -> Location:
    text = (text or "").strip()
    if not text:
        raise LocationNotFound("Location is empty.")

    if m := LATLNG.match(text):
        lat, lon = float(m[1]), float(m[2])
        _check_usa(lat, lon, text)
        return Location(lat, lon, f"{lat:.5f},{lon:.5f}")

    if m := CITY_ST.match(text):
        place = Place.objects.filter(name_norm=normalize_place_name(m["city"]), state=m["state"].upper()).first()
        if place:
            return Location(place.lat, place.lon, f"{place.name}, {place.state}")

    try:
        r = requests.get(settings.NOMINATIM_URL, timeout=settings.HTTP_TIMEOUT_SECONDS,
                         headers={"User-Agent": settings.HTTP_USER_AGENT},
                         params={"q": text, "format": "jsonv2", "limit": 1, "countrycodes": "us"})
        r.raise_for_status()
        hits = r.json()
    except (requests.RequestException, ValueError) as exc:
        raise LocationNotFound(f"Could not geocode '{text}': {exc}") from exc
    if not hits:
        raise LocationNotFound(f"Could not find '{text}' in the USA.")
    lat, lon = float(hits[0]["lat"]), float(hits[0]["lon"])
    _check_usa(lat, lon, text)
    return Location(lat, lon, hits[0].get("display_name", text), external_calls=1)
