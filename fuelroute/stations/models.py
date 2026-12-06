from django.contrib.gis.db import models


class Station(models.Model):
    """A truck stop from the OPIS price file, geocoded once at load time."""
    opis_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    price = models.DecimalField(max_digits=6, decimal_places=3)   # $/gal
    lat = models.FloatField()         
    lon = models.FloatField()
    location = models.PointField(geography=True, srid=4326)      
    geocode_source = models.CharField(max_length=20, default="gazetteer")

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state}) ${self.price}"


class Place(models.Model):
    """US city/town centroid from the Census Gazetteer. Lets 'City, ST' inputs resolve with no API call."""
    name = models.CharField(max_length=120)
    name_norm = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["name_norm", "state"], name="uniq_place_name_state")]

    def __str__(self):
        return f"{self.name}, {self.state}"
