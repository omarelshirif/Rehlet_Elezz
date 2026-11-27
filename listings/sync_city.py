"""Which cities the syncs pull, and how far each task got in each one.

SyncCity holds every city DealApp and Aqar list, each under the source's own id;
sync_cities.json is what both sources answered when the list was built (DealApp's
/production/city and Aqar's /next-api/cities). Employees choose the cities on the sync
page, and every run, scheduled or manual, reads that choice when it starts.
"""
from .matcher import norm_text
from .models import SyncCity, SyncProgress
from .wasalt import city_id as wasalt_city_id

DEALAPP, AQAR, HARAJ, WASALT, PROPERTY_FINDER = "dealapp", "aqar", "haraj", "wasalt", "propertyfinder"
# Every chosen city adds its own round of requests on the one DealApp account.
MAX_SELECTED_CITIES = 5
# Neither source says which region a city is in, so only the one we know is filled in.
REGIONS = {"الرياض": "منطقة الرياض"}


def same_city(name, other) -> bool:
    """Compared the way the matcher compares cities, so what a sync saves can match."""
    return bool(name) and norm_text(name) == norm_text(other)


def selected_cities(source):
    """The chosen cities that this source lists. Haraj and Property Finder take a city by its
    name, so any may be asked for; Wasalt's cities are the ones in its own list (see wasalt.py)."""
    cities = SyncCity.objects.filter(is_selected=True).order_by("id")
    if source in (HARAJ, PROPERTY_FINDER):
        return list(cities)
    if source == WASALT:
        return [city for city in cities if wasalt_city_id(city.name)]
    if source == DEALAPP:
        return list(cities.exclude(dealapp_id=""))
    return list(cities.filter(aqar_id__isnull=False))


def progress_for(task, city):
    return SyncProgress.objects.get_or_create(task=task, city=city)[0]


def region_of(city_name) -> str:
    return REGIONS.get(city_name, "")
