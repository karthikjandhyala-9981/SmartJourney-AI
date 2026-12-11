import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.services.planner_service import (
    PlannerError,
    generate_itinerary,
    regenerate_itinerary,
)

logger = logging.getLogger(__name__)

planner_bp = Blueprint("planner", __name__, url_prefix="/api/planner")


@planner_bp.route("/generate", methods=["POST"])
@require_auth
def generate_trip_itinerary():
    """
    Accept trip parameters, call planner_service, and return generated itinerary.
    """
    try:
        user_id = g.user_id
        body = request.get_json(silent=True)

        if not body or not isinstance(body, dict):
            return error_response(
                "Invalid request payload. Expected JSON object with trip parameters.",
                status=400,
            )

        destination = body.get("destination") or body.get("city")
        if not destination or not str(destination).strip():
            return error_response("Field 'destination' is required.", status=400)

        itinerary = generate_itinerary(body, user_id=user_id)

        return success_response(
            data=itinerary,
            message="Trip itinerary generated successfully",
            status=200,
        )
    except PlannerError as pe:
        logger.warning(
            "Planner generation error (status=%d): %s",
            pe.status_code,
            pe.detail,
        )
        return error_response(pe.user_message, status=pe.status_code)
    except Exception as e:
        logger.error("Unexpected error generating itinerary: %s", type(e).__name__)
        return error_response(
            "Unexpected server error while generating itinerary. Please try again.",
            status=500,
        )


@planner_bp.route("/regenerate", methods=["POST"])
@planner_bp.route("/regenerate/<trip_id>", methods=["POST"])
@require_auth
def regenerate_trip_route(trip_id=None):
    """
    Regenerate an existing trip's itinerary.
    trip_id can be passed as URL parameter or in the JSON request body.
    """
    target_trip_id = trip_id
    try:
        user_id = g.user_id
        body = request.get_json(silent=True) or {}
        if not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        target_trip_id = trip_id or body.get("trip_id") or body.get("tripId")
        if not target_trip_id:
            return error_response(
                "Trip ID is required to regenerate an existing trip.",
                status=400,
            )

        result = regenerate_itinerary(
            trip_id=target_trip_id,
            params=body,
            user_id=user_id,
        )

        return success_response(
            data=result,
            message="Trip itinerary regenerated successfully",
            status=200,
        )
    except PermissionError as pe:
        return error_response(str(pe), status=403)
    except PlannerError as pe:
        logger.warning(
            "Planner regeneration error for trip %s (status=%d): %s",
            target_trip_id,
            pe.status_code,
            pe.detail,
        )
        return error_response(pe.user_message, status=pe.status_code)
    except Exception as e:
        logger.error(
            "Unexpected error regenerating itinerary for trip %s: %s",
            target_trip_id,
            type(e).__name__,
        )
        return error_response(
            "Unexpected server error while regenerating itinerary. Please try again.",
            status=500,
        )
