# Fuel Route
Fuel Route is a Django application that calculates a route within the contiguous United States and selects fuel stops to minimize the trip's fuel cost.
It provides a JSON API and a Leaflet map for viewing the route and planned stops. The application uses PostGIS for station queries, OSRM or OpenRouteService for routing, and Nominatim or a local Census gazetteer for location lookup.
## Features
- Plans fuel purchases along a route
- Finds stations within the configured corridor
- Returns the route, fuel stops, fuel cost, and trip assumptions as JSON
- Displays the route and stops on an interactive map
- Caches repeated trip plans
## Requirements
- Docker and Docker Compose
- An optional OpenRouteService API key
- A Census `Places` gazetteer file for loading station locations
## Quick Start
1. Copy the environment template:
   ```bash
   cd fuelroute
   cp .env.example .env
   ```
2. Start PostGIS and the Django application:
   ```bash
   docker compose up --build
   ```
   The application is available at `http://localhost:8000`.
3. Load the included fuel-price data and a Census Places gazetteer:
   ```bash
   cp /path/to/2025_US_Places.zip data/
   docker compose exec web python manage.py load_stations \
     --gazetteer /app/data/2025_US_Places.zip
   ```
   Replace `/path/to/2025_US_Places.zip` with the local gazetteer file. The repository directory is mounted at `/app` in the container.
## Configuration
Key environment variables are defined in `.env.example`.
| Variable | Default | Description |
| --- | --- | --- |
| `ORS_API_KEY` | empty | OpenRouteService API key |
| `ROUTING_PROVIDER` | `ors` when a key is set, otherwise `osrm` | Routing provider |
| `HTTP_USER_AGENT` | assessment value | Identifying user agent for external HTTP requests |
| `VEHICLE_RANGE_MILES` | `500` | Maximum distance the vehicle can travel on a full tank |
| `VEHICLE_MPG` | `10` | Vehicle fuel efficiency |
| `CORRIDOR_MILES` | `10` | Maximum distance from the route to consider a station |
## API
Check application health:
```bash
curl http://localhost:8000/health/
```
Plan a route using JSON:
```bash
curl -X POST http://localhost:8000/api/route/ \
  -H "Content-Type: application/json" \
  -d '{"start":"Los Angeles, CA","finish":"Phoenix, AZ","start_fuel_gallons":10}'
```
The same endpoint accepts query parameters:
```bash
curl "http://localhost:8000/api/route/?start=Los%20Angeles%2C%20CA&finish=Phoenix%2C%20AZ&start_fuel_gallons=10"
```
Open the planned route in a map:
```text
http://localhost:8000/api/route/map/?start=Los%20Angeles%2C%20CA&finish=Phoenix%2C%20AZ
```
## Tests
Tests require PostgreSQL/PostGIS:
```bash
cd fuelroute
python manage.py test trips.tests
```
