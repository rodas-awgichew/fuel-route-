from django.urls import path

from . import views

app_name = "trips"
urlpatterns = [
    path("route/", views.RouteView.as_view(), name="route"),
    path("route/map/", views.map_view, name="map"),
]
