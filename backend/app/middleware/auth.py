import functools
import logging
from flask import request, g, jsonify
import firebase_admin
from firebase_admin import auth as firebase_auth
from app import is_firebase_initialized

logger = logging.getLogger(__name__)


def require_auth(f):
    """
    Decorator to verify Firebase Auth ID token from the Authorization header.
    - Extracts 'Bearer <token>' from the Authorization header.
    - Verifies token using firebase_admin.auth.verify_id_token().
    - Sets g.user_id (Firebase UID), g.user_email, and g.token_claims.
    - Returns 503 if Firebase is not initialized.
    - Returns 401 if missing, invalid, or expired token.
    """
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        # Check if Firebase is initialized
        if not is_firebase_initialized():
            return jsonify({
                "success": False,
                "error": "Authentication service unavailable. Firebase Admin is not configured or initialized.",
                "message": "Firebase configuration missing. Please check serviceAccountKey.json or FIREBASE_PROJECT_ID."
            }), 503

        token = None
        auth_header = request.headers.get("Authorization")
        if auth_header:
            parts = auth_header.split()
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1]
            else:
                return jsonify({
                    "success": False,
                    "error": "Invalid Authorization header",
                    "message": "Authorization header must be formatted as 'Bearer <token>'."
                }), 401
        else:
            # Fallback to checking body for token
            body_json = request.get_json(silent=True) if request.is_json else None
            if body_json and isinstance(body_json, dict):
                token = body_json.get("id_token") or body_json.get("idToken") or body_json.get("token")

        if not token:
            return jsonify({
                "success": False,
                "error": "Authorization token missing",
                "message": "Missing Authorization header with Bearer token or token in request body."
            }), 401

        try:
            decoded_token = firebase_auth.verify_id_token(token)
            g.user_id = decoded_token.get("uid")
            g.user_email = decoded_token.get("email")
            g.token_claims = decoded_token
            return f(*args, **kwargs)
        except firebase_auth.ExpiredIdTokenError:
            logger.warning("Firebase ID token has expired.")
            return jsonify({
                "success": False,
                "error": "Token expired",
                "message": "The authentication token has expired. Please log in again."
            }), 401
        except firebase_auth.InvalidIdTokenError as e:
            logger.warning("Invalid Firebase ID token: %s", e)
            return jsonify({
                "success": False,
                "error": "Invalid token",
                "message": "The authentication token is invalid."
            }), 401
        except Exception as e:
            logger.error("Authentication error: %s", e)
            return jsonify({
                "success": False,
                "error": "Authentication failed",
                "message": str(e)
            }), 401

    return decorated_function


def optional_auth(f):
    """
    Optional authentication decorator. Sets g.user_id and g.user_email if token is present and valid,
    but proceeds without error if absent.
    """
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        g.user_id = None
        g.user_email = None
        g.token_claims = None

        if not is_firebase_initialized():
            return f(*args, **kwargs)

        auth_header = request.headers.get("Authorization")
        if auth_header:
            parts = auth_header.split()
            if len(parts) == 2 and parts[0].lower() == "bearer":
                try:
                    decoded = firebase_auth.verify_id_token(parts[1])
                    g.user_id = decoded.get("uid")
                    g.user_email = decoded.get("email")
                    g.token_claims = decoded
                except Exception as e:
                    logger.debug("Optional auth token verification skipped: %s", e)

        return f(*args, **kwargs)

    return decorated_function
