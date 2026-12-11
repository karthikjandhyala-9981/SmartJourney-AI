import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.services.places_service import search_places, get_nearby, get_place_details
from app.services.maps_service import (
    get_route,
    calculate_distance,
    geocode_location,
    build_uber_ride_url,
    build_redbus_search_url,
    build_google_maps_directions_url,
)

logger = logging.getLogger(__name__)

maps_bp = Blueprint("maps", __name__, url_prefix="/api")


@maps_bp.route("/places/search", methods=["GET"])
@require_auth
def search_places_endpoint():
    """
    Search for places by text query.
    Query parameters:
    - query (or q): e.g. "museums in Paris" (required)
    - location: "lat,lng" string (optional)
    - radius: in meters (optional, default 5000)
    - type: e.g. "tourist_attraction", "restaurant" (optional)
    """
    try:
        query = request.args.get("query") or request.args.get("q")
        if not query or not str(query).strip():
            return error_response("Query parameter 'query' is required.", status=400)

        location = request.args.get("location")
        radius = int(request.args.get("radius", 5000))
        place_type = request.args.get("type")

        results = search_places(query=query.strip(), location=location, radius=radius, place_type=place_type)

        return success_response(
            data=results,
            message="Places searched successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error in places search: %s", e)
        return error_response(f"Places search failed: {str(e)}", status=500)


@maps_bp.route("/places/nearby", methods=["GET"])
@require_auth
def nearby_places_endpoint():
    """
    Search for nearby places (hotels, restaurants, attractions).
    Query parameters:
    - lat: latitude (required)
    - lng: longitude (required)
    - radius: in meters (optional, default 5000)
    - type: place type (optional, default 'tourist_attraction')
    """
    try:
        lat = request.args.get("lat") or request.args.get("latitude")
        lng = request.args.get("lng") or request.args.get("longitude")

        if lat is None or lng is None:
            return error_response("Query parameters 'lat' and 'lng' are required.", status=400)

        try:
            lat_f = float(lat)
            lng_f = float(lng)
        except ValueError:
            return error_response("Coordinates 'lat' and 'lng' must be valid numbers.", status=400)

        radius = int(request.args.get("radius", 5000))
        place_type = request.args.get("type", "tourist_attraction")

        results = get_nearby(lat=lat_f, lng=lng_f, radius=radius, place_type=place_type)

        return success_response(
            data=results,
            message="Nearby places retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error in nearby places: %s", e)
        return error_response(f"Nearby search failed: {str(e)}", status=500)


@maps_bp.route("/places/<place_id>", methods=["GET"])
@require_auth
def place_details_endpoint(place_id):
    """
    Get detailed information about a place by its Google Place ID.
    """
    try:
        if not place_id:
            return error_response("Place ID is required.", status=400)

        details = get_place_details(place_id)

        return success_response(
            data=details,
            message="Place details retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error in place details for %s: %s", place_id, e)
        return error_response(f"Failed to retrieve place details: {str(e)}", status=500)


@maps_bp.route("/maps/routes", methods=["POST"])
@require_auth
def calculate_route_endpoint():
    """
    Get route between two points.
    Request body:
    - origin: address or "lat,lng" string (required)
    - destination: address or "lat,lng" string (required)
    - mode: "driving", "walking", "bicycling", "transit" (optional, default "driving")
    """
    try:
        body = request.get_json()
        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON with 'origin' and 'destination'.", status=400)

        origin = body.get("origin")
        destination = body.get("destination")

        if not origin or not destination:
            return error_response("Both 'origin' and 'destination' are required.", status=400)

        mode = body.get("mode", "driving")

        route_data = get_route(origin=origin, destination=destination, mode=mode)

        return success_response(
            data=route_data,
            message="Route calculated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error calculating route: %s", e)
        return error_response(f"Failed to calculate route: {str(e)}", status=500)


@maps_bp.route("/maps/uber-link", methods=["POST"])
@require_auth
def create_uber_ride_link():
    """
    Generate an official Uber Universal Deep Link and Google Maps Directions URL
    between pickup and dropoff locations (with geocoded coordinates when available).
    """
    try:
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return error_response("Invalid request payload.", status=400)

        pickup = str(body.get("pickup") or body.get("origin") or "").strip()
        dropoff = str(body.get("dropoff") or body.get("destination") or "").strip()
        if not dropoff:
            return error_response("Drop-off location is required to prepare an Uber ride link.", status=400)

        pickup_coords = body.get("pickup_coords")
        dropoff_coords = body.get("dropoff_coords")

        if pickup and pickup.lower() not in ("my_location", "current location") and not pickup_coords:
            pickup_coords = geocode_location(pickup)
        if not dropoff_coords:
            dropoff_coords = geocode_location(dropoff)

        route_info = get_route(pickup or "my_location", dropoff, mode="driving") if pickup else {}
        uber_url = build_uber_ride_url(
            pickup=pickup,
            dropoff=dropoff,
            pickup_coords=pickup_coords or route_info.get("origin_coords"),
            dropoff_coords=dropoff_coords or route_info.get("destination_coords"),
        )
        gmaps_url = build_google_maps_directions_url(pickup, dropoff, mode="driving")

        return success_response(
            data={
                "pickup": pickup or "Current Location",
                "dropoff": dropoff,
                "pickup_coords": pickup_coords or route_info.get("origin_coords"),
                "dropoff_coords": dropoff_coords or route_info.get("destination_coords"),
                "distance_km": route_info.get("distance_km"),
                "distance_text": route_info.get("distance_text"),
                "duration_text": route_info.get("duration_text"),
                "uber_url": uber_url,
                "google_maps_url": gmaps_url,
            },
            message="Uber ride link prepared successfully",
            status=200,
        )
    except Exception as e:
        logger.error("Error creating Uber ride link: %s", type(e).__name__)
        return error_response("Failed to prepare Uber ride link.", status=500)


@maps_bp.route("/maps/redbus-link", methods=["POST"])
@require_auth
def create_redbus_booking_link():
    """
    Generate a pre-filled redBus search URL along with route distance/duration
    and official state RTC / Google Maps links.
    """
    try:
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return error_response("Invalid request payload.", status=400)

        origin = str(body.get("origin") or "").strip()
        destination = str(body.get("destination") or "").strip()
        if not origin or not destination:
            return error_response("Both origin and destination are required to search redBus.", status=400)

        journey_date = str(body.get("journey_date") or body.get("journeyDate") or "").strip()
        bus_preference = str(body.get("bus_preference") or body.get("busPreference") or "Any").strip()
        passengers = int(body.get("passengers") or 1)

        route_info = get_route(origin, destination, mode="driving")
        redbus_url = build_redbus_search_url(
            origin=origin,
            destination=destination,
            journey_date=journey_date,
            bus_preference=bus_preference,
        )
        gmaps_url = build_google_maps_directions_url(origin, destination, mode="transit")

        return success_response(
            data={
                "origin": origin,
                "destination": destination,
                "journey_date": journey_date,
                "bus_preference": bus_preference,
                "passengers": passengers,
                "origin_coords": route_info.get("origin_coords"),
                "destination_coords": route_info.get("destination_coords"),
                "distance_km": route_info.get("distance_km"),
                "distance_text": route_info.get("distance_text"),
                "duration_text": route_info.get("duration_text"),
                "redbus_url": redbus_url,
                "apsrtc_url": "https://www.apsrtconline.in/",
                "tsrtc_url": "https://www.tgsrtcbus.in/",
                "google_maps_url": gmaps_url,
            },
            message="redBus booking link prepared successfully",
            status=200,
        )
    except Exception as e:
        logger.error("Error creating redBus booking link: %s", type(e).__name__)
        return error_response("Failed to prepare redBus booking link.", status=500)
