import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, get_user_doc, create_user_doc, add_timestamps

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth_bp.route("/google", methods=["POST"])
@require_auth
def google_auth():
    """
    Handle Google authentication with Firebase ID token.
    Token is already verified by @require_auth, setting g.user_id, g.user_email, and g.token_claims.
    Creates or updates the user profile in Firestore.
    """
    try:
        user_id = g.user_id
        email = g.user_email or ""
        claims = g.token_claims or {}

        # Allow client to optionally pass profile updates in body
        body = request.get_json(silent=True) or {}
        display_name = (
            body.get("displayName")
            or body.get("display_name")
            or claims.get("name")
            or email.split("@")[0]
            if email else "Traveler"
        )
        photo_url = (
            body.get("photoURL")
            or body.get("photo_url")
            or claims.get("picture")
            or ""
        )

        existing_user = get_user_doc(user_id)
        if existing_user:
            # Update last login and any new profile photo/name if provided
            update_data = {
                "last_login_at": add_timestamps({})["updated_at"],
            }
            if display_name and not existing_user.get("displayName"):
                update_data["displayName"] = display_name
            if photo_url and not existing_user.get("photoURL"):
                update_data["photoURL"] = photo_url

            create_user_doc(user_id, update_data)
            existing_user.update(update_data)
            user_data = existing_user
        else:
            # Create new user document with defaults
            default_profile = {
                "uid": user_id,
                "email": email,
                "displayName": display_name,
                "photoURL": photo_url,
                "home_city": body.get("home_city") or "New York",
                "preferences": {
                    "travel_style": "Balanced",
                    "currency": "INR",
                    "budget_level": "Moderate",
                    "categories": ["Sightseeing", "Food & Dining", "Culture & Art"],
                    "notifications": True
                },
                "stats": {
                    "trips_count": 0,
                    "places_visited": 0,
                    "reviews_count": 0
                }
            }
            user_data = create_user_doc(user_id, default_profile) or default_profile
            user_data["id"] = user_id

        return success_response(
            data=user_data,
            message="User authenticated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error in google_auth: %s", e)
        return error_response(f"Authentication failed: {str(e)}", status=500)


@auth_bp.route("/me", methods=["GET"])
@require_auth
def get_current_user():
    """
    Return the current authenticated user's profile from Firestore.
    """
    try:
        user_id = g.user_id
        user_doc = get_user_doc(user_id)

        if not user_doc:
            # Fall back to token claims if document not yet synced
            claims = g.token_claims or {}
            user_doc = {
                "uid": user_id,
                "email": g.user_email,
                "displayName": claims.get("name") or (g.user_email.split("@")[0] if g.user_email else "Traveler"),
                "photoURL": claims.get("picture") or "",
                "home_city": "New York",
                "preferences": {
                    "travel_style": "Balanced",
                    "currency": "INR",
                    "budget_level": "Moderate",
                    "categories": ["Sightseeing", "Food & Dining", "Culture & Art"]
                }
            }

        return success_response(
            data=user_doc,
            message="User profile retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving user profile: %s", e)
        return error_response(f"Failed to retrieve user profile: {str(e)}", status=500)
