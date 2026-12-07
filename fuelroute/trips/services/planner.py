
from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from typing import Any, Optional

EPS = 1e-6


class InfeasibleRoute(Exception):
    def __init__(self, message: str, at_mile: float | None = None):
        super().__init__(message)
        self.at_mile = at_mile


@dataclass(frozen=True)
class Candidate:
    mile: float         
    price: float         
    ref: Any = None    


@dataclass(frozen=True)
class Purchase:
    mile: float
    price: float
    gallons: float
    ref: Any = None

    @property
    def cost(self) -> float:
        return self.gallons * self.price


@dataclass
class Plan:
    stops: list[Purchase] = field(default_factory=list)
    initial_fill: Optional[Purchase] = None
    arrival_fuel_gal: float = 0.0

    @property
    def purchases(self) -> list[Purchase]:
        return ([self.initial_fill] if self.initial_fill else []) + self.stops

    @property
    def total_cost(self) -> float:
        return sum(p.cost for p in self.purchases)

    @property
    def total_gallons(self) -> float:
        return sum(p.gallons for p in self.purchases)


def plan_fuel(candidates, total_miles: float, *, tank_gal: float = 50.0, mpg: float = 10.0,
              start_fuel_gal: float = 0.0) -> Plan:
    reach = tank_gal * mpg
    stations = sorted((c for c in candidates if 0.0 <= c.mile <= total_miles), key=lambda c: c.mile)


    if start_fuel_gal * mpg + EPS >= total_miles:
        return Plan(arrival_fuel_gal=start_fuel_gal - total_miles / mpg)
    if not stations:
        raise InfeasibleRoute("No fuel stations found near the route.")

    origin_price = stations[0].price
    nodes = [Candidate(0.0, origin_price, stations[0].ref)] + stations + [Candidate(total_miles, 0.0, None)]
    miles = [n.mile for n in nodes]
    last = len(nodes) - 1

    plan = Plan()
    fuel, i = float(start_fuel_gal), 0
    while i < last:
        here = nodes[i]
        j_max = bisect.bisect_right(miles, here.mile + reach + EPS) - 1
        if j_max <= i:
            gap = miles[i + 1] - here.mile
            raise InfeasibleRoute(
                f"No station within {reach:.0f} miles after mile {here.mile:.0f} "
                f"(next one is {gap:.0f} miles away).", at_mile=here.mile)
        window = range(i + 1, j_max + 1)

        cheaper = next((j for j in window if nodes[j].price < here.price - EPS), None)
        if cheaper is not None:
            nxt = cheaper
            buy = max(0.0, (miles[nxt] - here.mile) / mpg - fuel)
        else:
            nxt = min(window, key=lambda j: (nodes[j].price, -j))  # cheapest; tie -> farthest
            buy = tank_gal - fuel

        if buy > EPS:
            purchase = Purchase(here.mile, here.price, buy, here.ref)
            if i == 0:
                plan.initial_fill = purchase
            else:
                plan.stops.append(purchase)
        fuel += buy - (miles[nxt] - here.mile) / mpg
        i = nxt

    plan.arrival_fuel_gal = max(0.0, fuel)
    return plan
