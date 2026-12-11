import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, get_user_doc, create_user_doc, add_timestamps

logger = logging.getLogger(__name__)

users_bp = Blueprint("users", __name__, url_prefix="/api/users")


@users_bp.route("/profile", methods=["GET"])
@require_auth
def get_profile():
    """
    Get user profile from Firestore.
    """
    try:
        user_id = g.user_id
        profile = get_user_doc(user_id)

        if not profile:
            # Return baseline profile from auth claims
            claims = g.token_claims or {}
            profile = {
                "uid": user_id,
                "email": g.user_email or "",
                "displayName": claims.get("name") or (g.user_email.split("@")[0] if g.user_email else "Traveler"),
                "photoURL": claims.get("picture") or "",
                "home_city": "New York",
                "phone": "",
                "bio": "",
                "preferences": {
                    "travel_style": "Balanced",
                    "currency": "INR",
                    "budget_level": "Moderate",
                    "categories": ["Sightseeing", "Food & Dining", "Culture & Art"]
                }
            }

        return success_response(
            data=profile,
            message="User profile retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error getting user profile: %s", e)
        return error_response(f"Failed to retrieve profile: {str(e)}", status=500)


@users_bp.route("/profile", methods=["PUT"])
@require_auth
def update_profile():
    """
    Update user profile in Firestore (name, travel preferences, home city, bio, phone, etc.).
    """
    try:
        user_id = g.user_id
        data = request.get_json()

        if not data or not isinstance(data, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        # Whitelist allowed profile fields
        allowed_fields = [
            "displayName", "name", "photoURL", "home_city", "homeCity",
            "bio", "phone", "preferences", "currency"
        ]
        updates = {}
        for key in allowed_fields:
            if key in data:
                # Normalize home_city
                if key == "homeCity":
                    updates["home_city"] = data[key]
                elif key == "name":
                    updates["displayName"] = data[key]
                else:
                    updates[key] = data[key]

        if not updates:
            return error_response("No valid profile fields provided for update.", status=400)

        updated_profile = create_user_doc(user_id, updates)
        if not updated_profile:
            # Retrieve current doc if create_user_doc couldn't persist
            updated_profile = get_user_doc(user_id) or updates

        return success_response(
            data=updated_profile,
            message="Profile updated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error updating user profile: %s", e)
        return error_response(f"Failed to update profile: {str(e)}", status=500)
