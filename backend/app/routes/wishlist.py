import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, add_timestamps

logger = logging.getLogger(__name__)

wishlist_bp = Blueprint("wishlist", __name__, url_prefix="/api")


@wishlist_bp.route("/wishlist", methods=["GET"])
@require_auth
def get_wishlist():
    """
    List user's wishlist items.
    Filtered by g.user_id.
    """
    try:
        user_id = g.user_id
        db = get_db()
        items = []

        if db is not None:
            query = db.collection("wishlist").where("user_id", "==", user_id)
            for doc in query.stream():
                item = doc.to_dict()
                item["id"] = doc.id
                items.append(item)

            items.sort(key=lambda x: x.get("created_at") or "", reverse=True)

        return success_response(
            data=items,
            message="Wishlist items retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving wishlist: %s", e)
        return error_response(f"Failed to retrieve wishlist: {str(e)}", status=500)


@wishlist_bp.route("/wishlist", methods=["POST"])
@require_auth
def add_to_wishlist():
    """
    Add a place or destination to the wishlist.
    Filtered by g.user_id.
    """
    try:
        user_id = g.user_id
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        name = body.get("name") or body.get("title")
        if not name:
            return error_response("Field 'name' is required.", status=400)

        place_id = body.get("place_id") or body.get("placeId") or ""
        destination = body.get("destination") or body.get("city") or ""
        category = body.get("category") or "Attraction"
        rating = body.get("rating")
        photo_url = body.get("photo_url") or body.get("photoURL") or body.get("image_url") or ""
        notes = body.get("notes") or ""
        address = body.get("address") or ""
        location = body.get("location") or {}

        wishlist_doc = {
            "user_id": user_id,
            "name": name,
            "place_id": place_id,
            "destination": destination,
            "category": category,
            "rating": rating,
            "photo_url": photo_url,
            "notes": notes,
            "address": address,
            "location": location
        }
        wishlist_doc = add_timestamps(wishlist_doc, is_update=False)

        db = get_db()
        if db is not None:
            doc_ref = db.collection("wishlist").document()
            doc_ref.set(wishlist_doc)
            wishlist_doc["id"] = doc_ref.id
        else:
            wishlist_doc["id"] = "mock_wishlist_id"

        return success_response(
            data=wishlist_doc,
            message="Place added to wishlist successfully",
            status=201
        )
    except Exception as e:
        logger.error("Error adding to wishlist: %s", e)
        return error_response(f"Failed to add item to wishlist: {str(e)}", status=500)


@wishlist_bp.route("/wishlist/<item_id>", methods=["DELETE"])
@require_auth
def remove_from_wishlist(item_id):
    """
    Remove an item from the wishlist. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        if not item_id:
            return error_response("Wishlist item ID is required.", status=400)

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("wishlist").document(item_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Wishlist item not found", status=404)

        item_data = doc.to_dict()
        if item_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this wishlist item", status=403)

        doc_ref.delete()

        return success_response(
            data={"id": item_id},
            message="Item removed from wishlist successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error removing wishlist item %s: %s", item_id, e)
        return error_response(f"Failed to remove item from wishlist: {str(e)}", status=500)
