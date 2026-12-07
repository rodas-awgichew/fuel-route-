import json
import logging
from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views import View

from .services.locations import LocationNotFound
from .services.pipeline import plan_trip
from .services.planner import InfeasibleRoute
from .services.routing import RoutingError

log = logging.getLogger("trips")


class BadRequest(Exception):
    pass


def _params(request):
    """Accept ?start=&finish= on GET or a JSON body on POST."""
    if request.method == "POST":
        try:
            data = json.loads(request.body or b"{}")
        except json.JSONDecodeError as exc:
            raise BadRequest("Body must be valid JSON.") from exc
    else:
        data = request.GET
    start, finish = str(data.get("start", "")).strip(), str(data.get("finish", "")).strip()
    if not start or not finish:
        raise BadRequest("Both 'start' and 'finish' are required (e.g. 'Los Angeles, CA' or '34.05,-118.24').")
    try:
        fuel = float(data.get("start_fuel_gallons", 0) or 0)
    except (TypeError, ValueError) as exc:
        raise BadRequest("'start_fuel_gallons' must be a number.") from exc
    if not 0 <= fuel <= 50:
        raise BadRequest("'start_fuel_gallons' must be between 0 and the 50 gallon tank size.")
    return start, finish, fuel


def _run(request):
    start, finish, fuel = _params(request)
    return start, finish, plan_trip(start, finish, fuel)


ERRORS = {BadRequest: 400, LocationNotFound: 400, InfeasibleRoute: 422, RoutingError: 502}


def _error(exc):
    return JsonResponse({"error": type(exc).__name__, "detail": str(exc)}, status=ERRORS[type(exc)])


class RouteView(View):
    def get(self, request):
        return self._handle(request)

    post = get

    def _handle(self, request):
        try:
            start, finish, result = _run(request)
        except tuple(ERRORS) as exc:
            return _error(exc)
        qs = urlencode({"start": start, "finish": finish})
        result["map_url"] = request.build_absolute_uri(reverse("trips:map") + "?" + qs)
        return JsonResponse(result)


def map_view(request):
    try:
        _, _, result = _run(request)
    except tuple(ERRORS) as exc:
        return _error(exc)
    return render(request, "trips/map.html", {"plan": result})
