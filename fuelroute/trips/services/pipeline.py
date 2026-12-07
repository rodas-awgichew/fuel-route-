"""Request pipeline: resolve -> (cache) -> ONE route call -> PostGIS corridor query -> project -> plan."""
import hashlib
import logging
import time

from django.conf import settings
from django.contrib.gis.geos import LineString
from django.contrib.gis.measure import D
from django.core.cache import cache

from stations.models import Station

from . import routing
from .geo import cumulative_miles, decimate_route, project_onto_route
from .locations import resolve_location
from .planner import Candidate, plan_fuel

log = logging.getLogger("trips")
PROJECTION_SPACING_MILES = 0.5


def _cache_key(start, finish, start_fuel):
    raw = f"{start.lat:.3f},{start.lon:.3f}|{finish.lat:.3f},{finish.lon:.3f}|{start_fuel}|" \
          f"{settings.VEHICLE_RANGE_MILES}|{settings.VEHICLE_MPG}|{settings.CORRIDOR_MILES}"
    return "trip:" + hashlib.sha1(raw.encode()).hexdigest()


def plan_trip(start_text: str, finish_text: str, start_fuel_gal: float = 0.0) -> dict:
    t0 = time.perf_counter()
    start, finish = resolve_location(start_text), resolve_location(finish_text)
    key = _cache_key(start, finish, start_fuel_gal)

    if (hit := cache.get(key)) is not None:
        return {**hit, "meta": {"cached": True, "external_api_calls": 0,
                                "elapsed_ms": round((time.perf_counter() - t0) * 1000)}}

    mpg = settings.VEHICLE_MPG
    tank_gal = settings.VEHICLE_RANGE_MILES / mpg
    corridor = settings.CORRIDOR_MILES

    # single routing call
    route = routing.get_route((start.lat, start.lon), (finish.lat, finish.lon))
    cum = cumulative_miles(route.latlon)
    dec_latlon, dec_cum = decimate_route(route.latlon, cum, PROJECTION_SPACING_MILES)

    line = LineString([(lon, lat) for lat, lon in dec_latlon], srid=4326).simplify(0.003, preserve_topology=False)
    rows = list(Station.objects.filter(location__dwithin=(line, D(mi=corridor)))
                .values_list("id", "name", "address", "city", "state", "price", "lat", "lon"))

    # mile marker of each station along the real route
    scale = route.distance_miles / cum[-1] if cum[-1] else 1.0
    if rows:
        along, offset = project_onto_route(dec_latlon, dec_cum, [(r[6], r[7]) for r in rows])
        along = along * scale
    else:
        along, offset = [], []
    candidates = [Candidate(float(a), float(r[5]), ref=i) for i, (a, r) in enumerate(zip(along, rows))]

    # 4) optimise (raises InfeasibleRoute if a gap exceeds the vehicle's range)
    plan = plan_fuel(candidates, route.distance_miles, tank_gal=tank_gal, mpg=mpg, start_fuel_gal=start_fuel_gal)

    def station_json(order, p):
        r = rows[p.ref]
        return {"order": order, "station_id": r[0], "name": r[1], "address": r[2], "city": r[3], "state": r[4],
                "location": {"lat": r[6], "lon": r[7]},
                "mile_marker": round(p.mile, 1), "miles_off_route": round(float(offset[p.ref]), 1),
                "price_per_gallon": round(p.price, 3), "gallons": round(p.gallons, 2), "cost": round(p.cost, 2)}

    stops = [station_json(i, p) for i, p in enumerate(plan.stops, 1)]
    initial = None
    if plan.initial_fill:
        like = rows[plan.initial_fill.ref]
        initial = {"gallons": round(plan.initial_fill.gallons, 2),
                   "price_per_gallon": round(plan.initial_fill.price, 3),
                   "cost": round(plan.initial_fill.cost, 2),
                   "note": f"Fuel for the start of the trip, priced like the first station on the route "
                           f"({like[1]}, {like[3]}, {like[4]})."}

    geom = LineString([(lon, lat) for lat, lon in dec_latlon], srid=4326).simplify(0.002, preserve_topology=False)
    result = {
        "start": {"query": start_text, "resolved": start.label, "lat": start.lat, "lon": start.lon},
        "finish": {"query": finish_text, "resolved": finish.label, "lat": finish.lat, "lon": finish.lon},
        "route": {"distance_miles": round(route.distance_miles, 1),
                  "duration_hours": round(route.duration_hours, 2) if route.duration_hours else None,
                  "provider": route.provider,
                  "geometry": {"type": "LineString", "coordinates": [[x, y] for x, y in geom.coords]}},
        "initial_fill": initial,
        "fuel_stops": stops,
        "summary": {
            "total_fuel_cost_usd": round(plan.total_cost, 2),
            "total_gallons": round(plan.total_gallons, 2),
            "fuel_stops_count": len(stops),
            "assumptions": {"range_miles": settings.VEHICLE_RANGE_MILES, "mpg": mpg, "tank_gallons": tank_gal,
                            "start_fuel_gallons": start_fuel_gal, "corridor_miles": corridor},
        },
    }
    cache.set(key, result, settings.RESULT_CACHE_SECONDS)
    ext = start.external_calls + finish.external_calls + 1
    log.info("planned %s -> %s: %.0f mi, %d stops, %d candidates, %d external calls, %.0f ms",
             start.label, finish.label, route.distance_miles, len(stops), len(rows), ext,
             (time.perf_counter() - t0) * 1000)
    return {**result, "meta": {"cached": False, "external_api_calls": ext,
                               "candidate_stations": len(rows),
                               "elapsed_ms": round((time.perf_counter() - t0) * 1000)}}
