"""A listing's place on the map, as a Google Maps link the customer can open."""

# Saudi Arabia, roughly: anything outside is a wrong or empty position (0, 0 is common).
LATITUDES = (16.0, 33.0)
LONGITUDES = (34.0, 56.0)


def map_link(lat, lng) -> str:
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return ""
    if not (LATITUDES[0] <= lat <= LATITUDES[1] and LONGITUDES[0] <= lng <= LONGITUDES[1]):
        return ""
    return f"https://www.google.com/maps?q={lat:.6f},{lng:.6f}"


def dealapp_location(*ads: dict) -> dict:
    """{"location_url": …} from a DealApp ad: its own point ([lng, lat]), else REGA's address.
    Nothing when it has none, so what's stored stays."""
    for ad in ads:
        coordinates = ((ad.get("location") or {}).get("value") or {}).get("coordinates")
        if isinstance(coordinates, list) and len(coordinates) == 2:
            link = map_link(coordinates[1], coordinates[0])
            if link:
                return {"location_url": link}
        rega = (ad.get("regaRawData") or {}).get("location") or {}
        link = map_link(rega.get("latitude"), rega.get("longitude"))
        if link:
            return {"location_url": link}
    return {}


def aqar_location(listing: dict) -> dict:
    point = listing.get("location") or {}
    link = map_link(point.get("lat"), point.get("lng"))
    return {"location_url": link} if link else {}
