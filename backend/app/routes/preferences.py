import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, get_user_doc, create_user_doc

logger = logging.getLogger(__name__)

preferences_bp = Blueprint("preferences", __name__, url_prefix="/api")

DEFAULT_PREFERENCES = {
    "travel_style": "Balanced",
    "budget_range": "Moderate",
    "currency": "INR",
    "categories": ["Sightseeing", "Food & Dining", "Culture & Art"],
    "pace": "Medium",
    "dietary_restrictions": [],
    "transport_modes": ["Walking", "Public Transit", "Rideshare"]
}


@preferences_bp.route("/preferences", methods=["GET"])
@preferences_bp.route("/profile/preferences", methods=["GET"])
@require_auth
def get_preferences():
    """
    Get user preferences (travel categories, style, budget range, currency).
    """
    try:
        user_id = g.user_id
        user_doc = get_user_doc(user_id) or {}
        user_prefs = user_doc.get("preferences", {})

        # Merge with defaults
        merged = dict(DEFAULT_PREFERENCES)
        merged.update(user_prefs)

        return success_response(
            data=merged,
            message="Preferences retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving preferences: %s", e)
        return error_response(f"Failed to retrieve preferences: {str(e)}", status=500)


@preferences_bp.route("/preferences", methods=["PUT"])
@preferences_bp.route("/profile/preferences", methods=["PUT"])
@require_auth
def save_preferences():
    """
    Save or update user travel preferences.
    """
    try:
        user_id = g.user_id
        payload = request.get_json()

        if not payload or not isinstance(payload, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        # Support both wrapped { preferences: {...} } and direct preferences object
        pref_data = payload.get("preferences") if "preferences" in payload else payload

        if not isinstance(pref_data, dict):
            return error_response("Preferences data must be an object.", status=400)

        # Validate and clean preferences
        valid_keys = [
            "travel_style", "travelStyle", "budget_range", "budgetRange",
            "budget_level", "currency", "categories", "interests", "pace",
            "dietary_restrictions", "transport_modes", "theme", "notifications"
        ]

        cleaned_prefs = {}
        for k, v in pref_data.items():
            if k in valid_keys:
                # Normalize keys
                if k == "travelStyle":
                    cleaned_prefs["travel_style"] = v
                elif k == "budgetRange" or k == "budget_level":
                    cleaned_prefs["budget_range"] = v
                elif k == "interests":
                    cleaned_prefs["categories"] = v
                else:
                    cleaned_prefs[k] = v

        if not cleaned_prefs:
            return error_response("No valid preferences provided to update.", status=400)

        # Retrieve current preferences to merge
        user_doc = get_user_doc(user_id) or {}
        current_prefs = user_doc.get("preferences", dict(DEFAULT_PREFERENCES))
        current_prefs.update(cleaned_prefs)

        # Update Firestore
        create_user_doc(user_id, {"preferences": current_prefs})

        return success_response(
            data=current_prefs,
            message="Preferences updated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error saving preferences: %s", e)
        return error_response(f"Failed to update preferences: {str(e)}", status=500)
