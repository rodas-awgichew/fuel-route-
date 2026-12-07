import random
import unittest

import numpy as np

from trips.services.geo import cumulative_miles, decimate_route, haversine_miles, project_onto_route
from trips.services.planner import Candidate, InfeasibleRoute, plan_fuel


def brute_force_cost(stations, total_miles, tank, mpg, start_fuel):
    """Exhaustive DP over (node, integer gallons). Exact when distances are multiples of mpg."""
    pts = [(0, stations[0][1] if stations else 0)] + list(stations) + [(total_miles, 0)]
    INF = float("inf")
    best = {start_fuel: 0.0}
    for k in range(len(pts) - 1):
        mile, price = pts[k]
        need = (pts[k + 1][0] - mile) // mpg
        nxt = {}
        for f, c in best.items():
            for x in range(0, tank - f + 1):
                f2 = f + x - need
                if f2 < 0:
                    continue
                c2 = c + x * price
                if c2 < nxt.get(f2, INF):
                    nxt[f2] = c2
        best = nxt
        if not best:
            return None
    return min(best.values())


class PlannerOptimalityTests(unittest.TestCase):
    def test_matches_exhaustive_dp_on_random_instances(self):
        rng = random.Random(42)
        checked = 0
        for _ in range(3000):
            mpg, tank = 10, rng.randint(8, 16)
            n = rng.randint(3, 12)
            total = rng.randint(3, 45) * mpg
            marks = sorted(rng.sample(range(1, total // mpg), min(n, total // mpg - 1)))
            stations = [(m * mpg, rng.randint(250, 450) / 100) for m in marks]
            start = rng.choice([0, 0, 0, rng.randint(0, tank)])
            expected = brute_force_cost(stations, total, tank, mpg, start)
            cands = [Candidate(m, p) for m, p in stations]
            if expected is None:
                with self.assertRaises(InfeasibleRoute):
                    plan_fuel(cands, total, tank_gal=tank, mpg=mpg, start_fuel_gal=start)
                continue
            plan = plan_fuel(cands, total, tank_gal=tank, mpg=mpg, start_fuel_gal=start)
            self.assertAlmostEqual(plan.total_cost, expected, places=6,
                                   msg=f"{stations=} {total=} {tank=} {start=}")
            checked += 1
        self.assertGreater(checked, 1500)  


class PlannerBehaviourTests(unittest.TestCase):
    def test_buys_only_what_is_needed_before_a_cheaper_station(self):
        # origin $4, cheap station at mile 200 ($2). Should NOT fill the tank at origin.
        plan = plan_fuel([Candidate(50, 4.0), Candidate(200, 2.0)], 400)
        self.assertAlmostEqual(plan.initial_fill.gallons, 20.0) 
        self.assertEqual(len(plan.stops), 1)
        self.assertAlmostEqual(plan.stops[0].mile, 200)
        self.assertAlmostEqual(plan.stops[0].gallons, 20.0)    
        self.assertAlmostEqual(plan.total_cost, 20 * 4.0 + 20 * 2.0)
        self.assertAlmostEqual(plan.arrival_fuel_gal, 0.0)

    def test_short_trip_buys_exact_gallons(self):
        plan = plan_fuel([Candidate(10, 3.0)], 100)
        self.assertAlmostEqual(plan.total_gallons, 10.0)
        self.assertAlmostEqual(plan.total_cost, 30.0)
        self.assertEqual(plan.stops, [])

    def test_free_start_tank_short_trip_costs_nothing(self):
        plan = plan_fuel([Candidate(10, 3.0)], 100, start_fuel_gal=50)
        self.assertEqual(plan.total_cost, 0.0)

    def test_gap_larger_than_range_raises(self):
        with self.assertRaises(InfeasibleRoute) as ctx:
            plan_fuel([Candidate(10, 3.0), Candidate(700, 3.0)], 800)
        self.assertAlmostEqual(ctx.exception.at_mile, 10)

    def test_no_stations_raises(self):
        with self.assertRaises(InfeasibleRoute):
            plan_fuel([], 300)

    def test_cross_country_scale_is_fast_and_never_exceeds_tank(self):
        rng = random.Random(1)
        cands = [Candidate(m, rng.uniform(2.8, 4.2)) for m in sorted(rng.uniform(0, 3000) for _ in range(1500))]
        plan = plan_fuel(cands, 3000)
        self.assertAlmostEqual(plan.total_gallons, 300.0, places=6)   
        for p in plan.purchases:
            self.assertLessEqual(p.gallons, 50.0 + 1e-6)


class GeoTests(unittest.TestCase):
    def test_haversine_known_distance(self):
        # Los Angeles -> New York is about 2,445 miles great-circle
        d = float(haversine_miles(34.0522, -118.2437, 40.7128, -74.0060))
        self.assertTrue(2435 < d < 2455, d)

    def test_projection_returns_miles_along_and_offset(self):
        route = np.array([[40.0, -100.0 + 0.002 * i] for i in range(5001)])   
        cum = cumulative_miles(route)
        dec, dcum = decimate_route(route, cum, 0.25)
        self.assertLess(len(dec), len(route))
        pts = np.array([[40.1, -95.0], [39.95, -97.0]])                    
        along, off = project_onto_route(dec, dcum, pts)
        self.assertAlmostEqual(along[0], cum[2500], delta=0.3)
        self.assertAlmostEqual(along[1], cum[1500], delta=0.3)
        self.assertAlmostEqual(off[0], 0.1 * 69.09, delta=0.5)


if __name__ == "__main__":
    unittest.main()
