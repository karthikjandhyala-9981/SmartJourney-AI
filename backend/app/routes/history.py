import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db

logger = logging.getLogger(__name__)

history_bp = Blueprint("history", __name__, url_prefix="/api")


@history_bp.route("/history", methods=["GET"])
@require_auth
def get_travel_history():
    """
    Get user's travel history.
    Retrieves entries from the dedicated 'history' collection as well as any
    trips marked with status 'completed' in 'trips' collection.
    Filtered strictly by g.user_id.
    """
    try:
        user_id = g.user_id
        db = get_db()
        history_records = []

        if db is not None:
            # 1. Fetch from explicit 'history' collection
            try:
                for doc in db.collection("history").where("user_id", "==", user_id).stream():
                    rec = doc.to_dict()
                    rec["id"] = doc.id
                    history_records.append(rec)
            except Exception as e:
                logger.warning("Error reading from history collection: %s", e)

            # 2. Fetch completed trips from 'trips' collection
            try:
                completed_trips = db.collection("trips").where("user_id", "==", user_id).where("status", "==", "completed").stream()
                for doc in completed_trips:
                    t = doc.to_dict()
                    history_records.append({
                        "id": f"trip_hist_{doc.id}",
                        "trip_id": doc.id,
                        "user_id": user_id,
                        "title": t.get("title"),
                        "destination": t.get("destination"),
                        "start_date": t.get("start_date") or t.get("startDate"),
                        "end_date": t.get("end_date") or t.get("endDate"),
                        "places_visited": len(t.get("itinerary", [])),
                        "total_spent": t.get("total_estimated_cost") or t.get("budget", 0),
                        "currency": t.get("currency", "INR"),
                        "created_at": t.get("created_at")
                    })
            except Exception as e:
                logger.warning("Error fetching completed trips for history: %s", e)

            # Sort descending by date
            history_records.sort(key=lambda x: x.get("start_date") or x.get("created_at") or "", reverse=True)

        return success_response(
            data=history_records,
            message="Travel history retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving travel history: %s", e)
        return error_response(f"Failed to retrieve travel history: {str(e)}", status=500)
