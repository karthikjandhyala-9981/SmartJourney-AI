import logging
from datetime import datetime
from flask import Blueprint, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, get_user_doc
from app.services.booking_service import compute_bookings_summary, normalize_booking_record
from app.services.weather_service import get_current_weather

logger = logging.getLogger(__name__)

dashboard_bp = Blueprint("dashboard", __name__, url_prefix="/api")


@dashboard_bp.route("/dashboard", methods=["GET"])
@require_auth
def get_dashboard():
    """
    Get aggregated dashboard statistics for the authenticated user:
    - Upcoming trips count & list
    - Saved places (wishlist) count
    - Total bookings count
    - Budget statistics (total spent vs budget)
    - Recent personalized recommendations
    - Real-time weather for home city
    - Recent travel history
    """
    try:
        user_id = g.user_id
        db = get_db()

        if db is None:
            return error_response("Database unavailable", status=503)
        # 1. User Profile & Home City
        user_profile = get_user_doc(user_id) or {}
        home_city = (
            user_profile.get("home_city")
            or user_profile.get("homeCity")
            or ""
        )

        # 2. Defaults for database aggregates
        weather_data = {}
        upcoming_trips = []
        upcoming_trips_count = 0
        total_trips_count = 0
        saved_places_count = 0
        total_bookings_count = 0
        total_budget = 0.0
        total_spent = 0.0
        recent_history = []
        recent_recommendations = []

        if db is not None:
            # Trips
            try:
                trips_ref = db.collection("trips").where("user_id", "==", user_id).stream()
                all_trips = []
                today_str = datetime.now().strftime("%Y-%m-%d")

                for doc in trips_ref:
                    t = doc.to_dict()
                    t["id"] = doc.id
                    all_trips.append(t)

                total_trips_count = len(all_trips)

                for t in all_trips:
                    start_date = t.get("start_date") or t.get("startDate") or ""
                    status = (t.get("status") or "").lower()
                    trip_budget = float(t.get("budget") or t.get("total_budget") or 0.0)
                    total_budget += trip_budget

                    if status == "upcoming" or (start_date >= today_str and status != "completed"):
                        upcoming_trips.append(t)
                    elif status == "completed" or (start_date and start_date < today_str):
                        recent_history.append(t)

                upcoming_trips_count = len(upcoming_trips)
                # Sort upcoming trips by start date
                upcoming_trips.sort(key=lambda x: x.get("start_date") or x.get("startDate") or "9999-99-99")
                # Sort history descending
                recent_history.sort(key=lambda x: x.get("start_date") or x.get("startDate") or "", reverse=True)
                recent_history = recent_history[:5]
            except Exception as e:
                logger.warning("Error fetching trips for dashboard: %s", e)

            # Saved Places (Wishlist)
            try:
                wishlist_ref = db.collection("wishlist").where("user_id", "==", user_id).stream()
                saved_places_count = sum(1 for _ in wishlist_ref)
            except Exception as e:
                logger.warning("Error counting wishlist: %s", e)

            # Bookings
            try:
                bookings_ref = db.collection("bookings").where("user_id", "==", user_id).stream()
                bookings_list = []
                for b_doc in bookings_ref:
                    bookings_list.append(normalize_booking_record(b_doc.id, b_doc.to_dict()))
                booking_summary = compute_bookings_summary(bookings_list)
                total_bookings_count = booking_summary["total_bookings"]
                total_spent += booking_summary["actual_booking_expenses"]
            except Exception as e:
                logger.warning("Error counting bookings: %s", e)

            # Budget / Expenses
            try:
                expenses_ref = db.collection("budget").where("user_id", "==", user_id).stream()
                for exp_doc in expenses_ref:
                    exp = exp_doc.to_dict()
                    total_spent += float(exp.get("amount") or 0.0)
            except Exception as e:
                logger.warning("Error calculating budget spent: %s", e)

        # Fallback recommendations based on user preferences
        user_prefs = user_profile.get("preferences", {})
        preferred_style = user_prefs.get("travel_style") or "Balanced"
        recent_recommendations = []  # No invented scores or recommendations.


        # Weather for Home City or next upcoming trip destination
        weather_city = home_city or (upcoming_trips[0].get("destination") if upcoming_trips else "")
        if weather_city:
            weather_data = get_current_weather(weather_city)
            if weather_data.get("is_mock"):
                weather_data = {}
            elif weather_data.get("temperature") is None and weather_data.get("temp") is not None:
                weather_data["temperature"] = weather_data["temp"]

        dashboard_data = {
            "upcoming_trips_count": upcoming_trips_count,
            "upcoming_trips": upcoming_trips[:3],
            "total_trips_count": total_trips_count,
            "saved_places_count": saved_places_count,
            "total_bookings": total_bookings_count,
            "budget_stats": {
                "total_budget": round(total_budget, 2),
                "total_spent": round(total_spent, 2),
                "remaining_budget": round(max(0.0, total_budget - total_spent), 2),
                "currency": user_profile.get("preferences", {}).get("currency", "INR")
            },
            "recent_recommendations": recent_recommendations,
            "weather": weather_data,
            "home_city": home_city or weather_city,
            "recent_history": recent_history
        }

        return success_response(
            data=dashboard_data,
            message="Dashboard data retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving dashboard: %s", e)
        return error_response(f"Failed to retrieve dashboard: {str(e)}", status=500)
