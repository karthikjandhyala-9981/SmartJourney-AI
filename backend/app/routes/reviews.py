import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, add_timestamps, get_user_doc

logger = logging.getLogger(__name__)

reviews_bp = Blueprint("reviews", __name__, url_prefix="/api")


@reviews_bp.route("/reviews", methods=["GET"])
@require_auth
def list_reviews():
    """
    List reviews. Optionally filter by place_id or trip_id.
    """
    try:
        place_id = request.args.get("place_id") or request.args.get("placeId")
        trip_id = request.args.get("trip_id") or request.args.get("tripId")
        mine = request.args.get("mine", "false").lower() in ("true", "1", "yes")

        db = get_db()
        reviews = []

        if db is not None:
            query = db.collection("reviews")

            if mine:
                query = query.where("user_id", "==", g.user_id)
            elif place_id:
                query = query.where("place_id", "==", place_id)
            elif trip_id:
                query = query.where("trip_id", "==", trip_id)

            for doc in query.stream():
                r = doc.to_dict()
                r["id"] = doc.id
                reviews.append(r)

            reviews.sort(key=lambda x: x.get("created_at") or "", reverse=True)

        return success_response(
            data=reviews,
            message="Reviews retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving reviews: %s", e)
        return error_response(f"Failed to retrieve reviews: {str(e)}", status=500)


@reviews_bp.route("/reviews", methods=["POST"])
@require_auth
def submit_review():
    """
    Submit a review (rating 1-5, text, place_id/place_name).
    """
    try:
        user_id = g.user_id
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        rating = body.get("rating")
        if rating is None:
            return error_response("Field 'rating' is required.", status=400)

        try:
            rating_val = float(rating)
            if rating_val < 1.0 or rating_val > 5.0:
                return error_response("Rating must be between 1.0 and 5.0.", status=400)
        except ValueError:
            return error_response("Rating must be a numeric value.", status=400)

        text = (body.get("text") or body.get("comment") or "").strip()
        if not text:
            return error_response("Review text cannot be empty.", status=400)

        place_id = body.get("place_id") or body.get("placeId") or ""
        place_name = body.get("place_name") or body.get("placeName") or "Place"
        trip_id = body.get("trip_id") or body.get("tripId") or ""

        # Fetch author profile name and photo
        user_doc = get_user_doc(user_id) or {}
        author_name = user_doc.get("displayName") or (g.user_email.split("@")[0] if g.user_email else "Traveler")
        author_photo = user_doc.get("photoURL") or ""

        review_doc = {
            "user_id": user_id,
            "user_name": author_name,
            "user_photo": author_photo,
            "place_id": place_id,
            "place_name": place_name,
            "trip_id": trip_id,
            "rating": rating_val,
            "text": text,
        }
        review_doc = add_timestamps(review_doc, is_update=False)

        db = get_db()
        if db is not None:
            doc_ref = db.collection("reviews").document()
            doc_ref.set(review_doc)
            review_doc["id"] = doc_ref.id
        else:
            review_doc["id"] = "mock_review_id"

        return success_response(
            data=review_doc,
            message="Review submitted successfully",
            status=201
        )
    except Exception as e:
        logger.error("Error submitting review: %s", e)
        return error_response(f"Failed to submit review: {str(e)}", status=500)


@reviews_bp.route("/reviews/<review_id>", methods=["PUT"])
@require_auth
def edit_review(review_id):
    """
    Edit an existing review. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("reviews").document(review_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Review not found", status=404)

        review_data = doc.to_dict()
        if review_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this review", status=403)

        updates = {}
        if "rating" in body:
            try:
                r_val = float(body["rating"])
                if 1.0 <= r_val <= 5.0:
                    updates["rating"] = r_val
                else:
                    return error_response("Rating must be between 1.0 and 5.0.", status=400)
            except ValueError:
                return error_response("Rating must be a numeric value.", status=400)

        if "text" in body or "comment" in body:
            new_text = (body.get("text") or body.get("comment") or "").strip()
            if new_text:
                updates["text"] = new_text

        if not updates:
            return error_response("No valid fields provided to update.", status=400)

        updates = add_timestamps(updates, is_update=True)
        doc_ref.update(updates)

        review_data.update(updates)
        review_data["id"] = review_id

        return success_response(
            data=review_data,
            message="Review updated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error editing review %s: %s", review_id, e)
        return error_response(f"Failed to update review: {str(e)}", status=500)


@reviews_bp.route("/reviews/<review_id>", methods=["DELETE"])
@require_auth
def delete_review(review_id):
    """
    Delete a review. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("reviews").document(review_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Review not found", status=404)

        review_data = doc.to_dict()
        if review_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this review", status=403)

        doc_ref.delete()

        return success_response(
            data={"id": review_id},
            message="Review deleted successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error deleting review %s: %s", review_id, e)
        return error_response(f"Failed to delete review: {str(e)}", status=500)
