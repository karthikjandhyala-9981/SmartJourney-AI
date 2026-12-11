import logging
import math
import re
from datetime import datetime
from urllib.parse import urlencode
import requests
from config import config

logger = logging.getLogger(__name__)

DIRECTIONS_API_URL = "https://maps.googleapis.com/maps/api/directions/json"
DISTANCE_MATRIX_API_URL = "https://maps.googleapis.com/maps/api/distancematrix/json"
GOOGLE_GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1"
NOMINATIM_HEADERS = {"User-Agent": "SmartJourneyAI/1.0 (Travel Planner College Project)"}


def _haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate distance in kilometers between two points using the Haversine formula."""
    r = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def _parse_coordinate(val):
    """Parse 'lat,lng' string, dict, or tuple/list into (lat, lng) floats, or None."""
    if isinstance(val, (tuple, list)) and len(val) >= 2:
        try:
            return float(val[0]), float(val[1])
        except (TypeError, ValueError):
            return None
    if isinstance(val, dict) and "lat" in val and "lng" in val:
        try:
            return float(val["lat"]), float(val["lng"])
        except (TypeError, ValueError):
            return None
    if isinstance(val, str) and "," in val:
        parts = val.split(",")
        if len(parts) == 2:
            try:
                lat_v, lng_v = float(parts[0].strip()), float(parts[1].strip())
                if -90 <= lat_v <= 90 and -180 <= lng_v <= 180:
                    return lat_v, lng_v
            except ValueError:
                return None
    return None


def geocode_location(location) -> dict:
    """
    Resolve a location string or 'lat,lng' into {'lat', 'lng', 'formatted_address', 'nickname'}.
    Uses Google Geocoding API when configured, otherwise free OpenStreetMap Nominatim.
    """
    coord = _parse_coordinate(location)
    if coord:
        return {
            "lat": coord[0],
            "lng": coord[1],
            "formatted_address": f"{coord[0]:.5f}, {coord[1]:.5f}",
            "nickname": "Pinned Location",
        }

    text = str(location or "").strip()
    if not text:
        return None

    api_key = config.GOOGLE_MAPS_API_KEY
    if api_key:
        try:
            resp = requests.get(
                GOOGLE_GEOCODE_URL,
                params={"address": text, "key": api_key},
                timeout=5,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "OK" and data.get("results"):
                    top = data["results"][0]
                    loc = top.get("geometry", {}).get("location", {})
                    if loc.get("lat") is not None and loc.get("lng") is not None:
                        return {
                            "lat": float(loc["lat"]),
                            "lng": float(loc["lng"]),
                            "formatted_address": top.get("formatted_address", text),
                            "nickname": text.split(",")[0].strip()[:60],
                        }
        except Exception as e:
            logger.warning("Google Geocoding failed for '%s': %s", text, type(e).__name__)

    try:
        resp = requests.get(
            NOMINATIM_SEARCH_URL,
            params={"q": text, "format": "json", "limit": 1},
            headers=NOMINATIM_HEADERS,
            timeout=5,
        )
        if resp.status_code == 200:
            items = resp.json()
            if isinstance(items, list) and items:
                top = items[0]
                return {
                    "lat": float(top["lat"]),
                    "lng": float(top["lon"]),
                    "formatted_address": top.get("display_name", text),
                    "nickname": text.split(",")[0].strip()[:60],
                }
    except Exception as e:
        logger.warning("Nominatim geocoding failed for '%s': %s", text, type(e).__name__)

    return None


def build_google_maps_directions_url(origin: str, destination: str, mode: str = "driving") -> str:
    """Build an official Google Maps Directions link."""
    params = {
        "api": "1",
        "destination": str(destination or "").strip(),
        "travelmode": (mode or "driving").lower(),
    }
    if origin and str(origin).strip() and str(origin).strip().lower() not in ("my_location", "current location"):
        params["origin"] = str(origin).strip()
    return f"https://www.google.com/maps/dir/?{urlencode(params)}"


def build_uber_ride_url(
    pickup: str = "",
    dropoff: str = "",
    pickup_coords: dict = None,
    dropoff_coords: dict = None,
) -> str:
    """
    Build an official Uber Universal Ride Request Deep Link (https://m.uber.com/ul/).
    Opens the native Uber app on mobile or m.uber.com in browser with prefilled pickup & dropoff.
    """
    params = [("action", "setPickup")]

    pickup_clean = str(pickup or "").strip()
    use_my_location = not pickup_clean or pickup_clean.lower() in ("my_location", "current location", "my location")

    if use_my_location and not (pickup_coords and pickup_coords.get("lat") is not None):
        params.append(("pickup", "my_location"))
    else:
        if pickup_coords and pickup_coords.get("lat") is not None and pickup_coords.get("lng") is not None:
            params.append(("pickup[latitude]", f"{float(pickup_coords['lat']):.6f}"))
            params.append(("pickup[longitude]", f"{float(pickup_coords['lng']):.6f}"))
            addr = pickup_coords.get("formatted_address") or pickup_clean
            nick = pickup_coords.get("nickname") or pickup_clean.split(",")[0].strip() or "Pickup"
        else:
            addr = pickup_clean
            nick = pickup_clean.split(",")[0].strip() or "Pickup"
        if addr:
            params.append(("pickup[formatted_address]", addr[:180]))
        if nick:
            params.append(("pickup[nickname]", nick[:60]))

    dropoff_clean = str(dropoff or "").strip()
    if dropoff_coords and dropoff_coords.get("lat") is not None and dropoff_coords.get("lng") is not None:
        params.append(("dropoff[latitude]", f"{float(dropoff_coords['lat']):.6f}"))
        params.append(("dropoff[longitude]", f"{float(dropoff_coords['lng']):.6f}"))
        d_addr = dropoff_coords.get("formatted_address") or dropoff_clean
        d_nick = dropoff_coords.get("nickname") or dropoff_clean.split(",")[0].strip() or "Destination"
        if d_addr:
            params.append(("dropoff[formatted_address]", d_addr[:180]))
        if d_nick:
            params.append(("dropoff[nickname]", d_nick[:60]))
    elif dropoff_clean:
        params.append(("dropoff[formatted_address]", dropoff_clean[:180]))
        params.append(("dropoff[nickname]", dropoff_clean.split(",")[0].strip()[:60] or "Destination"))

    return f"https://m.uber.com/ul/?{urlencode(params)}"


_MONTH_ABBR = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def build_redbus_search_url(
    origin: str = "",
    destination: str = "",
    journey_date: str = "",
    bus_preference: str = "Any",
) -> str:
    """
    Build a pre-filled redBus search URL (https://www.redbus.in/bus-tickets/{from}-to-{to})
    with fromCityName, toCityName, onward (DD-MMM-YYYY), and busType query parameters.
    """
    from_city = str(origin or "").split(",")[0].strip()
    to_city = str(destination or "").split(",")[0].strip()
    if not from_city or not to_city:
        return "https://www.redbus.in/"

    from_slug = re.sub(r"[^a-z0-9]+", "-", from_city.lower()).strip("-") or "source"
    to_slug = re.sub(r"[^a-z0-9]+", "-", to_city.lower()).strip("-") or "destination"

    pref_lower = str(bus_preference or "").lower()
    if "non-ac" in pref_lower or "non ac" in pref_lower:
        bus_type = "Non-A/C"
    elif "ac" in pref_lower or "volvo" in pref_lower or "multi-axle" in pref_lower:
        bus_type = "A/C"
    else:
        bus_type = "Any"

    query_params = [
        ("fromCityName", from_city),
        ("toCityName", to_city),
    ]
    if journey_date and str(journey_date).strip():
        try:
            dt = datetime.strptime(str(journey_date).strip()[:10], "%Y-%m-%d")
            onward_str = f"{dt.day:02d}-{_MONTH_ABBR[dt.month - 1]}-{dt.year}"
            query_params.append(("onward", onward_str))
        except ValueError:
            pass

    query_params.extend([
        ("srcCountry", "IND"),
        ("destCountry", "IND"),
        ("opId", "0"),
        ("busType", bus_type),
    ])
    return f"https://www.redbus.in/bus-tickets/{from_slug}-to-{to_slug}?{urlencode(query_params)}"


def _osrm_route(origin_coords: dict, dest_coords: dict, mode: str = "driving") -> dict:
    """Query OSRM public router for road distance and duration when Google Maps key is absent."""
    profile_map = {"driving": "driving", "walking": "foot", "bicycling": "bike", "transit": "driving"}
    profile = profile_map.get((mode or "driving").lower(), "driving")
    coords_path = (
        f"{origin_coords['lng']},{origin_coords['lat']};"
        f"{dest_coords['lng']},{dest_coords['lat']}"
    )
    resp = requests.get(
        f"{OSRM_ROUTE_URL}/{profile}/{coords_path}",
        params={"overview": "false"},
        timeout=5,
    )
    if resp.status_code == 200:
        data = resp.json()
        if data.get("code") == "Ok" and data.get("routes"):
            r = data["routes"][0]
            dist_km = round(float(r.get("distance", 0.0)) / 1000.0, 1)
            dur_mins = max(1, round(float(r.get("duration", 0.0)) / 60.0))
            return {
                "distance_km": dist_km,
                "distance_text": f"{dist_km} km",
                "duration_minutes": dur_mins,
                "duration_text": f"{dur_mins} mins",
                "is_estimated": False,
                "provider": "osrm",
            }
    return None


def calculate_distance(origin, destination, mode: str = "driving") -> dict:
    """
    Calculate distance and duration between origin and destination.
    Uses Google Distance Matrix when configured, otherwise Nominatim + OSRM / Haversine.
    """
    api_key = config.GOOGLE_MAPS_API_KEY
    origin_str = origin if isinstance(origin, str) else f"{origin[0]},{origin[1]}"
    dest_str = destination if isinstance(destination, str) else f"{destination[0]},{destination[1]}"

    if api_key:
        try:
            params = {
                "origins": origin_str,
                "destinations": dest_str,
                "mode": mode,
                "key": api_key,
            }
            response = requests.get(DISTANCE_MATRIX_API_URL, params=params, timeout=6)
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "OK":
                    row = data.get("rows", [{}])[0]
                    element = row.get("elements", [{}])[0]
                    if element.get("status") == "OK":
                        distance = element.get("distance", {})
                        duration = element.get("duration", {})
                        distance_km = round(distance.get("value", 0) / 1000.0, 1)
                        duration_mins = round(duration.get("value", 0) / 60.0)
                        return {
                            "origin": str(origin_str),
                            "destination": str(dest_str),
                            "mode": mode,
                            "distance_km": distance_km,
                            "distance_text": distance.get("text", f"{distance_km} km"),
                            "duration_minutes": duration_mins,
                            "duration_text": duration.get("text", f"{duration_mins} mins"),
                            "is_estimated": False,
                            "provider": "google_maps",
                        }
        except Exception as e:
            logger.warning("Google Distance Matrix error: %s", type(e).__name__)

    c1 = geocode_location(origin_str)
    c2 = geocode_location(dest_str)

    if c1 and c2:
        try:
            osrm = _osrm_route(c1, c2, mode=mode)
            if osrm:
                return {
                    "origin": c1.get("formatted_address", str(origin_str)),
                    "destination": c2.get("formatted_address", str(dest_str)),
                    "origin_coords": c1,
                    "destination_coords": c2,
                    "mode": mode,
                    **osrm,
                }
        except Exception as e:
            logger.warning("OSRM route lookup failed: %s", type(e).__name__)

        km = _haversine_distance(c1["lat"], c1["lng"], c2["lat"], c2["lng"])
        est_km = round(max(0.5, km * 1.3), 1)
    else:
        est_km = 8.5

    speed_map = {"driving": 35.0, "walking": 4.5, "bicycling": 15.0, "transit": 25.0}
    speed = speed_map.get((mode or "driving").lower(), 35.0)
    minutes = max(5, int((est_km / speed) * 60))

    return {
        "origin": str(origin_str),
        "destination": str(dest_str),
        "origin_coords": c1,
        "destination_coords": c2,
        "mode": mode,
        "distance_km": est_km,
        "distance_text": f"{est_km} km",
        "duration_minutes": minutes,
        "duration_text": f"{minutes} mins",
        "is_estimated": True,
        "provider": "haversine_estimate",
    }


def get_route(origin, destination, mode: str = "driving") -> dict:
    """
    Get route directions, distance, coordinates, Google Maps link, and Uber ride deep link.
    """
    api_key = config.GOOGLE_MAPS_API_KEY
    origin_str = origin if isinstance(origin, str) else f"{origin[0]},{origin[1]}"
    dest_str = destination if isinstance(destination, str) else f"{destination[0]},{destination[1]}"
    gmaps_url = build_google_maps_directions_url(origin_str, dest_str, mode=mode)

    if api_key:
        try:
            params = {
                "origin": origin_str,
                "destination": dest_str,
                "mode": mode,
                "key": api_key,
            }
            response = requests.get(DIRECTIONS_API_URL, params=params, timeout=8)
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "OK" and data.get("routes"):
                    route = data["routes"][0]
                    leg = route.get("legs", [{}])[0]
                    distance = leg.get("distance", {})
                    duration = leg.get("duration", {})
                    start_loc = leg.get("start_location", {})
                    end_loc = leg.get("end_location", {})

                    origin_coords = (
                        {
                            "lat": float(start_loc["lat"]),
                            "lng": float(start_loc["lng"]),
                            "formatted_address": leg.get("start_address", origin_str),
                            "nickname": str(origin_str).split(",")[0].strip()[:60],
                        }
                        if start_loc.get("lat") is not None
                        else None
                    )
                    dest_coords = (
                        {
                            "lat": float(end_loc["lat"]),
                            "lng": float(end_loc["lng"]),
                            "formatted_address": leg.get("end_address", dest_str),
                            "nickname": str(dest_str).split(",")[0].strip()[:60],
                        }
                        if end_loc.get("lat") is not None
                        else None
                    )

                    steps = []
                    for step in leg.get("steps", []):
                        instruction = step.get("html_instructions", "")
                        clean_instruction = (
                            instruction.replace("<b>", "")
                            .replace("</b>", "")
                            .replace('<div style="font-size:0.9em">', " (")
                            .replace("</div>", ")")
                        )
                        steps.append({
                            "instruction": clean_instruction,
                            "distance_text": step.get("distance", {}).get("text", ""),
                            "duration_text": step.get("duration", {}).get("text", ""),
                        })

                    return {
                        "origin": leg.get("start_address", str(origin_str)),
                        "destination": leg.get("end_address", str(dest_str)),
                        "origin_coords": origin_coords,
                        "destination_coords": dest_coords,
                        "mode": mode,
                        "distance_km": round(distance.get("value", 0) / 1000.0, 1),
                        "distance_text": distance.get("text", ""),
                        "duration_minutes": round(duration.get("value", 0) / 60.0),
                        "duration_text": duration.get("text", ""),
                        "summary": route.get("summary", ""),
                        "steps": steps,
                        "polyline": route.get("overview_polyline", {}).get("points", ""),
                        "google_maps_url": gmaps_url,
                        "uber_url": build_uber_ride_url(origin_str, dest_str, origin_coords, dest_coords),
                        "is_estimated": False,
                        "provider": "google_maps",
                    }
        except Exception as e:
            logger.warning("Google Directions API failed: %s", type(e).__name__)

    dist_info = calculate_distance(origin_str, dest_str, mode=mode)
    origin_coords = dist_info.get("origin_coords")
    dest_coords = dist_info.get("destination_coords")

    return {
        "origin": dist_info.get("origin", str(origin_str)),
        "destination": dist_info.get("destination", str(dest_str)),
        "origin_coords": origin_coords,
        "destination_coords": dest_coords,
        "mode": mode,
        "distance_km": dist_info["distance_km"],
        "distance_text": dist_info["distance_text"],
        "duration_minutes": dist_info["duration_minutes"],
        "duration_text": dist_info["duration_text"],
        "summary": f"{mode.title()} route from {origin_str} to {dest_str}",
        "steps": [
            {
                "instruction": f"Depart from {origin_str} towards {dest_str}",
                "distance_text": dist_info["distance_text"],
                "duration_text": dist_info["duration_text"],
            },
            {
                "instruction": f"Arrive at {dest_str}",
                "distance_text": "0 m",
                "duration_text": "0 mins",
            },
        ],
        "polyline": "",
        "google_maps_url": gmaps_url,
        "uber_url": build_uber_ride_url(origin_str, dest_str, origin_coords, dest_coords),
        "is_estimated": dist_info.get("is_estimated", True),
        "provider": dist_info.get("provider", "openstreetmap"),
    }
