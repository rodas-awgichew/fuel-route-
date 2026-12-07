# Load the OPIS fuel-price CSV, geocode it once, and store it in PostGIS.

import csv
import difflib
import io
import json
import re
import time
import zipfile
from collections import defaultdict
from pathlib import Path

import requests
from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand, CommandError

from stations.geocoding import normalize_place_name
from stations.models import Place, Station

US_STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH "
                "NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())

FIPS_TO_USPS = dict(zip(
    "01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56".split(),
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()))

class Command(BaseCommand):
    help = "Load, deduplicate and geocode the OPIS fuel price CSV into PostGIS."

    def add_arguments(self, parser):
        parser.add_argument("--csv", default=str(settings.BASE_DIR / "data" / "fuel-prices.csv"))
        parser.add_argument("--gazetteer", required=True,
                            help="Census Gazetteer 'Places' national file (.txt or .zip), from census.gov.")
        parser.add_argument("--price-strategy", choices=["min", "mean", "max"], default="min",
                            help="Several CSV rows can share one OPIS id with different prices (default: lowest).")
        parser.add_argument("--refine", action="store_true", help="Refine coordinates with Nominatim (slow, resumable).")
        parser.add_argument("--refine-cache", default=str(settings.BASE_DIR / "data" / "nominatim_cache.jsonl"))

    #  helpers
    def read_gazetteer(self, path):
        p = Path(path)
        if not p.exists():
            raise CommandError(f"Gazetteer file not found: {p}")
        if p.suffix == ".zip":
            with zipfile.ZipFile(p) as z:
                name = next(n for n in z.namelist() if n.lower().endswith(".txt"))
                text = z.read(name).decode("utf-8-sig", errors="replace")
        else:
            text = p.read_text(encoding="utf-8-sig", errors="replace")

        header = text.splitlines()[0]
        delimiter = max(["\t", "|", ","], key=header.count)       # Census changed formats between years
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        reader.fieldnames = [f.strip() for f in reader.fieldnames]
        cols = set(reader.fieldnames)
        if not {"NAME", "INTPTLAT", "INTPTLONG"} <= cols or not ({"USPS", "GEOID"} & cols):
            raise CommandError(
                f"This doesn't look like the Census *Places* file. Columns found: {reader.fieldnames}. "
                "Need NAME, INTPTLAT, INTPTLONG and USPS (or GEOID).")

        places = {}
        for row in reader:
            row = {k: (v or "").strip() for k, v in row.items() if k}
            state = row.get("USPS") or FIPS_TO_USPS.get(row.get("GEOID", "")[:2], "")
            if state not in US_STATES:
                continue
            key = (normalize_place_name(row["NAME"], strip_suffix=True), state)
            is_cdp = row["NAME"].lower().endswith(" cdp")
            area = float(row.get("ALAND_SQMI") or 0)
            rank = (not is_cdp, area)                    
            if key not in places or rank > places[key][0]:
                places[key] = (rank, row["NAME"], float(row["INTPTLAT"]), float(row["INTPTLONG"]))
        return places

    def read_stations(self, path, strategy):
        groups = defaultdict(list)
        skipped_non_us = 0
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            reader.fieldnames = [f.strip() for f in reader.fieldnames]
            for row in reader:
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                if row["State"].upper() not in US_STATES:
                    skipped_non_us += 1
                    continue
                groups[int(row["OPIS Truckstop ID"])].append(row)
        agg = {"min": min, "max": max, "mean": lambda xs: sum(xs) / len(xs)}[strategy]
        stations = []
        for opis_id, rows in groups.items():
            first = rows[0]
            stations.append({
                "opis_id": opis_id,
                "name": first["Truckstop Name"].strip(),
                "address": first["Address"].strip(),
                "city": first["City"].strip(),
                "state": first["State"].strip().upper(),
                "price": round(agg([float(r["Retail Price"]) for r in rows]), 3),
            })
        return stations, skipped_non_us

    def refine(self, stations, cache_path):
        """Nominatim POI lookup, constrained to a box around the city centroid. Resumable via a jsonl cache."""
        cache = {}
        cp = Path(cache_path)
        if cp.exists():
            for line in cp.read_text().splitlines():
                rec = json.loads(line)
                cache[rec["opis_id"]] = rec
        session = requests.Session()
        session.headers["User-Agent"] = settings.HTTP_USER_AGENT
        todo = [s for s in stations if s["opis_id"] not in cache]
        self.stdout.write(f"Refining: {len(cache)} cached, {len(todo)} to query (about {len(todo) / 60:.0f} min).")
        with cp.open("a") as out:
            for n, s in enumerate(todo, 1):
                d, q = 0.3, re.sub(r"#\s*\d+", "", f"{s['name']}, {s['city']}, {s['state']}").strip()
                params = {"q": q, "format": "jsonv2", "limit": 1, "countrycodes": "us", "bounded": 1,
                          "viewbox": f"{s['lon'] - d},{s['lat'] + d},{s['lon'] + d},{s['lat'] - d}"}
                rec = {"opis_id": s["opis_id"], "lat": None, "lon": None}
                try:
                    r = session.get(settings.NOMINATIM_URL, params=params, timeout=settings.HTTP_TIMEOUT_SECONDS)
                    r.raise_for_status()
                    hits = r.json()
                    if hits:
                        rec.update(lat=float(hits[0]["lat"]), lon=float(hits[0]["lon"]))
                except (requests.RequestException, ValueError, KeyError) as exc:
                    self.stderr.write(f"  {s['opis_id']}: {exc}")
                    time.sleep(5)
                    continue                                 
                out.write(json.dumps(rec) + "\n")
                out.flush()
                cache[s["opis_id"]] = rec
                if n % 100 == 0:
                    self.stdout.write(f"  {n}/{len(todo)}")
                time.sleep(1.05)                             
        refined = 0
        for s in stations:
            rec = cache.get(s["opis_id"])
            if rec and rec["lat"] is not None:
                s.update(lat=rec["lat"], lon=rec["lon"], source="nominatim")
                refined += 1
        self.stdout.write(f"Refined {refined} stations via Nominatim.")

    #  main
    def handle(self, *args, **opts):
        places = self.read_gazetteer(opts["gazetteer"])
        self.stdout.write(f"Gazetteer: {len(places)} US places.")

        Place.objects.all().delete()
        Place.objects.bulk_create(
            [Place(name=v[1], name_norm=k[0], state=k[1], lat=v[2], lon=v[3]) for k, v in places.items()],
            batch_size=5000)

        by_state = defaultdict(list)
        for (name, state) in places:
            by_state[state].append(name)

        stations, skipped = self.read_stations(opts["csv"], opts["price_strategy"])
        self.stdout.write(f"CSV: {len(stations)} unique US stations ({skipped} non-US rows skipped).")

        exact = fuzzy = 0
        located, misses = [], []
        for s in stations:
            norm = normalize_place_name(s["city"])
            hit = places.get((norm, s["state"]))
            if hit:
                exact += 1
            else:
                close = difflib.get_close_matches(norm, by_state[s["state"]], n=1, cutoff=0.88)
                hit = places.get((close[0], s["state"])) if close else None
                fuzzy += bool(hit)
            if not hit:
                misses.append(s)
                continue
            s.update(lat=hit[2], lon=hit[3], source="gazetteer")
            located.append(s)
        self.stdout.write(f"Geocoded: {exact} exact, {fuzzy} fuzzy, {len(misses)} unmatched (dropped).")
        for s in misses[:15]:
            self.stdout.write(f"  unmatched: {s['city']}, {s['state']} ({s['name']})")

        if opts["refine"]:
            self.refine(located, opts["refine_cache"])

        objs = [Station(opis_id=s["opis_id"], name=s["name"], address=s["address"], city=s["city"],
                        state=s["state"], price=s["price"], lat=s["lat"], lon=s["lon"],
                        location=Point(s["lon"], s["lat"], srid=4326), geocode_source=s["source"])
                for s in located]
        Station.objects.bulk_create(
            objs, batch_size=1000, update_conflicts=True, unique_fields=["opis_id"],
            update_fields=["name", "address", "city", "state", "price", "lat", "lon", "location", "geocode_source"])
        self.stdout.write(self.style.SUCCESS(f"Stored {len(objs)} stations."))
