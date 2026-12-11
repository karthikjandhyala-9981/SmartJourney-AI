import logging
from urllib.parse import quote_plus
import requests
from config import config

logger = logging.getLogger(__name__)

PLACES_API_BASE = "https://maps.googleapis.com/maps/api/place"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {"User-Agent": "SmartJourneyAI/1.0 (Travel Planner College Project)"}


def _search_osm_places(query: str, limit: int = 8) -> dict:
    """Fallback free places discovery via OpenStreetMap Nominatim when Google Places API key is absent."""
    try:
        resp = requests.get(
            NOMINATIM_SEARCH_URL,
            params={
                "q": query,
                "format": "json",
                "addressdetails": 1,
                "limit": limit,
            },
            headers=NOMINATIM_HEADERS,
            timeout=6,
        )
        if resp.status_code == 200:
            raw = resp.json()
            results = []
            for item in raw if isinstance(raw, list) else []:
                lat_v = float(item["lat"])
                lng_v = float(item["lon"])
                display_name = item.get("display_name", "")
                short_name = item.get("name") or (display_name.split(",")[0].strip() if display_name else query)
                results.append({
                    "place_id": f"osm_{item.get('osm_id', '')}",
                    "name": short_name,
                    "address": display_name,
                    "rating": None,
                    "user_ratings_total": 0,
                    "price_level": None,
                    "types": [item.get("type") or item.get("class") or "place"],
                    "location": {"lat": lat_v, "lng": lng_v},
                    "open_now": None,
                    "photo_reference": None,
                    "source": "openstreetmap",
                    "google_maps_url": f"https://www.google.com/maps/search/?api=1&query={quote_plus(f'{short_name} {display_name}')}",
                    "uber_url": f"https://m.uber.com/ul/?action=setPickup&pickup=my_location&dropoff[latitude]={lat_v:.6f}&dropoff[longitude]={lng_v:.6f}&dropoff[nickname]={quote_plus(short_name)}&dropoff[formatted_address]={quote_plus(display_name[:180])}",
                })
            return {
                "results": results,
                "total": len(results),
                "status": "OK" if results else "ZERO_RESULTS",
                "provider": "openstreetmap",
            }
    except Exception as e:
        logger.warning("OpenStreetMap Nominatim search failed: %s", type(e).__name__)
    return {
        "results": [],
        "total": 0,
        "warning": "Places search unavailable right now. Use external Google Maps links.",
    }


def _format_place(place_item: dict) -> dict:
    """Format a raw Google Places API result into a standardized dictionary."""
    geometry = place_item.get("geometry", {})
    location = geometry.get("location", {})
    photos = place_item.get("photos", [])
    photo_reference = photos[0].get("photo_reference") if photos else None

    return {
        "place_id": place_item.get("place_id"),
        "name": place_item.get("name"),
        "address": place_item.get("formatted_address") or place_item.get("vicinity"),
        "rating": place_item.get("rating"),
        "user_ratings_total": place_item.get("user_ratings_total", 0),
        "price_level": place_item.get("price_level"),
        "types": place_item.get("types", []),
        "location": {
            "lat": location.get("lat"),
            "lng": location.get("lng")
        },
        "open_now": place_item.get("opening_hours", {}).get("open_now"),
        "photo_reference": photo_reference
    }


def search_places(query: str, location: str = None, radius: int = 5000, place_type: str = None) -> dict:
    """
    Search for places using Google Places Text Search API.
    - query: e.g. "museums in Paris" or "Eiffel Tower"
    - location: optional "lat,lng" string
    - radius: search radius in meters
    - place_type: e.g. "tourist_attraction", "restaurant", "lodging"

    If API key is missing, returns empty results with configuration warning.
    """
    api_key = config.GOOGLE_MAPS_API_KEY
    if not api_key:
        logger.info("GOOGLE_MAPS_API_KEY not set; using OpenStreetMap Nominatim search for '%s'.", query)
        return _search_osm_places(query)

    try:
        url = f"{PLACES_API_BASE}/textsearch/json"
        params = {
            "query": query,
            "key": api_key,
        }
        if location:
            params["location"] = location
            params["radius"] = radius
        if place_type:
            params["type"] = place_type

        response = requests.get(url, params=params, timeout=6)
        if response.status_code == 200:
            data = response.json()
            status = data.get("status")
            if status in ("OK", "ZERO_RESULTS"):
                raw_results = data.get("results", [])
                formatted = [_format_place(p) for p in raw_results]
                return {
                    "results": formatted,
                    "total": len(formatted),
                    "status": status
                }
            else:
                warning_msg = f"Google Places API responded with status: {status} ({data.get('error_message', '')})"
                logger.warning(warning_msg)
                return {
                    "results": [],
                    "total": 0,
                    "warning": warning_msg
                }
        else:
            warning_msg = f"Google Places API request failed with HTTP {response.status_code}"
            logger.warning(warning_msg)
            return {
                "results": [],
                "total": 0,
                "warning": warning_msg
            }
    except Exception as e:
        warning_msg = f"Exception during Google Places search: {str(e)}"
        logger.error(warning_msg)
        return {
            "results": [],
            "total": 0,
            "warning": warning_msg
        }


def get_nearby(lat: float, lng: float, radius: int = 5000, place_type: str = "tourist_attraction") -> dict:
    """
    Search for nearby places using Google Places Nearby Search API.
    Common place_types: 'tourist_attraction', 'restaurant', 'lodging', 'cafe', 'museum'.

    If API key is missing, returns empty results with configuration warning.
    """
    api_key = config.GOOGLE_MAPS_API_KEY
    if not api_key:
        warning_msg = "GOOGLE_MAPS_API_KEY is not configured. Google Places nearby search unavailable."
        logger.warning(warning_msg)
        return {
            "results": [],
            "total": 0,
            "warning": warning_msg
        }

    try:
        url = f"{PLACES_API_BASE}/nearbysearch/json"
        params = {
            "location": f"{lat},{lng}",
            "radius": radius,
            "key": api_key,
        }
        if place_type:
            params["type"] = place_type

        response = requests.get(url, params=params, timeout=6)
        if response.status_code == 200:
            data = response.json()
            status = data.get("status")
            if status in ("OK", "ZERO_RESULTS"):
                raw_results = data.get("results", [])
                formatted = [_format_place(p) for p in raw_results]
                return {
                    "results": formatted,
                    "total": len(formatted),
                    "status": status
                }
            else:
                warning_msg = f"Google Places Nearby API status: {status} ({data.get('error_message', '')})"
                logger.warning(warning_msg)
                return {
                    "results": [],
                    "total": 0,
                    "warning": warning_msg
                }
        else:
            warning_msg = f"Google Places Nearby request failed with HTTP {response.status_code}"
            logger.warning(warning_msg)
            return {
                "results": [],
                "total": 0,
                "warning": warning_msg
            }
    except Exception as e:
        warning_msg = f"Exception during Google Places nearby search: {str(e)}"
        logger.error(warning_msg)
        return {
            "results": [],
            "total": 0,
            "warning": warning_msg
        }


def get_place_details(place_id: str) -> dict:
    """
    Get detailed information about a place using Google Places Details API.
    Returns details dict or empty result with warning.
    """
    api_key = config.GOOGLE_MAPS_API_KEY
    if not api_key:
        warning_msg = "GOOGLE_MAPS_API_KEY is not configured. Google Place details unavailable."
        logger.warning(warning_msg)
        return {
            "result": None,
            "warning": warning_msg
        }

    try:
        url = f"{PLACES_API_BASE}/details/json"
        params = {
            "place_id": place_id,
            "fields": "place_id,name,formatted_address,formatted_phone_number,geometry,rating,user_ratings_total,price_level,opening_hours,website,photos,reviews,types",
            "key": api_key
        }
        response = requests.get(url, params=params, timeout=6)
        if response.status_code == 200:
            data = response.json()
            if data.get("status") == "OK":
                result = data.get("result", {})
                formatted = _format_place(result)
                formatted["website"] = result.get("website")
                formatted["phone"] = result.get("formatted_phone_number")
                formatted["opening_hours"] = result.get("opening_hours", {}).get("weekday_text", [])
                return {
                    "result": formatted,
                    "status": "OK"
                }
            else:
                warning_msg = f"Google Place details status: {data.get('status')} ({data.get('error_message', '')})"
                return {
                    "result": None,
                    "warning": warning_msg
                }
        else:
            warning_msg = f"Google Place details request failed with HTTP {response.status_code}"
            return {
                "result": None,
                "warning": warning_msg
            }
    except Exception as e:
        warning_msg = f"Exception fetching place details for {place_id}: {str(e)}"
        logger.error(warning_msg)
        return {
            "result": None,
            "warning": warning_msg
        }
