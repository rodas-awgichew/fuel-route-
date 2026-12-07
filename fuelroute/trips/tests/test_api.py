"""End-to-end API tests. Need PostGIS:  python manage.py test trips.tests.test_api"""
from unittest import mock

import numpy as np
from django.contrib.gis.geos import Point
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from stations.models import Station
from trips.services.geo import cumulative_miles
from trips.services.routing import RouteResult

START, FINISH = "34.0,-118.0", "34.0,-108.0"      


def fake_route():
    lons = np.linspace(-118.0, -108.0, 2000)
    latlon = np.c_[np.full_like(lons, 34.0), lons]
    return RouteResult(latlon, float(cumulative_miles(latlon)[-1]), 9.0, "fake")


def add_station(opis_id, lon, price, lat=34.0, name=None):
    Station.objects.create(opis_id=opis_id, name=name or f"Stop {opis_id}", address="I-10", city="Town",
                           state="AZ", price=price, lat=lat, lon=lon,
                           location=Point(lon, lat, srid=4326))


class RouteApiTests(TestCase):
    def setUp(self):
        cache.clear()
        add_station(1, -117.0, 3.50)
        add_station(2, -114.0, 3.00, name="Cheap Stop")
        add_station(3, -111.0, 3.60)
        add_station(4, -109.0, 3.20)
        add_station(5, -113.0, 1.00, lat=37.0, name="Decoy 200+ miles off route")

    def get(self):
        return self.client.get(reverse("trips:route"), {"start": START, "finish": FINISH})

    @mock.patch("trips.services.pipeline.routing.get_route", side_effect=lambda *a: fake_route())
    def test_plan_and_cost(self, get_route):
        res = self.get()
        self.assertEqual(res.status_code, 200)
        body = res.json()
        names = [s["name"] for s in body["fuel_stops"]]
        self.assertNotIn("Decoy 200+ miles off route", names)
        self.assertEqual(names, ["Cheap Stop"])                     
        # exactly distance / 10 mpg gallons are burned, and the cost adds up
        self.assertAlmostEqual(body["summary"]["total_gallons"], body["route"]["distance_miles"] / 10, delta=0.05)
        parts = body["initial_fill"]["cost"] + sum(s["cost"] for s in body["fuel_stops"])
        self.assertAlmostEqual(body["summary"]["total_fuel_cost_usd"], parts, delta=0.02)
        self.assertEqual(body["meta"]["external_api_calls"], 1)
        get_route.assert_called_once()

    @mock.patch("trips.services.pipeline.routing.get_route", side_effect=lambda *a: fake_route())
    def test_second_identical_request_is_cached(self, get_route):
        self.get()
        again = self.get().json()
        self.assertTrue(again["meta"]["cached"])
        self.assertEqual(again["meta"]["external_api_calls"], 0)
        get_route.assert_called_once()

    @mock.patch("trips.services.pipeline.routing.get_route", side_effect=lambda *a: fake_route())
    def test_gap_longer_than_range_returns_422(self, _):
        Station.objects.filter(opis_id__in=[2, 3]).delete()           # only the mile-57 station is left: 516 mi to the finish > 500 mi range
        Station.objects.filter(opis_id=4).delete()
        res = self.get()
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["error"], "InfeasibleRoute")

    def test_missing_params_returns_400(self):
        res = self.client.get(reverse("trips:route"), {"start": "x"})
        self.assertEqual(res.status_code, 400)

    def test_outside_usa_returns_400(self):
        res = self.client.get(reverse("trips:route"), {"start": "51.5,-0.12", "finish": FINISH})
        self.assertEqual(res.status_code, 400)

    @mock.patch("trips.services.pipeline.routing.get_route", side_effect=lambda *a: fake_route())
    def test_map_page_renders(self, _):
        res = self.client.get(reverse("trips:map"), {"start": START, "finish": FINISH})
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "leaflet")
