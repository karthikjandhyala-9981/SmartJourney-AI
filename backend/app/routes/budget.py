import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.services.booking_service import (
    BookingError,
    compute_bookings_summary,
    list_user_bookings,
    list_user_trips,
    verify_trip_ownership,
)
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, add_timestamps

logger = logging.getLogger(__name__)

budget_bp = Blueprint("budget", __name__, url_prefix="/api")


@budget_bp.route("/budget", methods=["GET"])
@require_auth
def get_budget():
    """
    Get user's budget and expenses for a trip or all user trips.
    Combines manual budget entries and active user-recorded booking expenses without double-counting.
    """
    try:
        user_id = g.user_id
        trip_id = (request.args.get("trip_id") or request.args.get("tripId") or "").strip()
        db = get_db()

        allocated_budget = 0.0
        currency = "INR"
        expenses = []
        breakdown = {
            "Accommodation": 0.0,
            "Food & Dining": 0.0,
            "Transportation": 0.0,
            "Activities & Sightseeing": 0.0,
            "Shopping": 0.0,
            "Other": 0.0,
        }

        booking_summary = {
            "estimated_reservation_expenses": 0.0,
            "actual_booking_expenses": 0.0,
            "transportation_expenses": 0.0,
            "accommodation_expenses": 0.0,
            "experience_expenses": 0.0,
        }

        if db is not None:
            if trip_id:
                t_data = verify_trip_ownership(db, trip_id, user_id)
                trips = [t_data] if t_data else []
            else:
                trips = list_user_trips(user_id, db=db)

            allocated_budget = round(
                sum(float(t.get("budget") or t.get("total_budget") or 0.0) for t in trips),
                2,
            )
            if trips:
                currency = str(trips[0].get("currency") or "INR").upper()

            # Query manual expenses from 'budget' collection
            query = db.collection("budget").where("user_id", "==", user_id)
            if trip_id:
                query = query.where("trip_id", "==", trip_id)

            for doc in query.stream():
                exp = doc.to_dict()
                exp["id"] = doc.id
                expenses.append(exp)

                cat = exp.get("category") or "Other"
                amt = float(exp.get("amount") or 0.0)

                matched_cat = "Other"
                for k in breakdown.keys():
                    if k.lower() in cat.lower() or cat.lower() in k.lower():
                        matched_cat = k
                        break
                breakdown[matched_cat] = round(breakdown[matched_cat] + amt, 2)

            expenses.sort(key=lambda x: x.get("date") or x.get("created_at") or "", reverse=True)

            # Compute booking expenses directly from bookings collection (single source of truth)
            user_bookings = list_user_bookings(user_id, db=db)
            booking_summary = compute_bookings_summary(
                user_bookings,
                trips=trips,
                trip_id=trip_id or None,
            )

            breakdown["Transportation"] = round(
                breakdown["Transportation"] + booking_summary["transportation_expenses"], 2
            )
            breakdown["Accommodation"] = round(
                breakdown["Accommodation"] + booking_summary["accommodation_expenses"], 2
            )
            breakdown["Activities & Sightseeing"] = round(
                breakdown["Activities & Sightseeing"] + booking_summary["experience_expenses"], 2
            )

        total_spent = round(sum(breakdown.values()), 2)
        remaining = round(allocated_budget - total_spent, 2) if allocated_budget > 0 else 0.0

        return success_response(
            data={
                "trip_id": trip_id or None,
                "allocated_budget": allocated_budget,
                "original_trip_budget": allocated_budget,
                "total_spent": total_spent,
                "remaining_budget": remaining,
                "estimated_reservation_expenses": booking_summary["estimated_reservation_expenses"],
                "actual_booking_expenses": booking_summary["actual_booking_expenses"],
                "transportation_expenses": booking_summary["transportation_expenses"],
                "accommodation_expenses": booking_summary["accommodation_expenses"],
                "experience_expenses": booking_summary["experience_expenses"],
                "currency": currency,
                "category_breakdown": breakdown,
                "expenses": expenses,
                "count": len(expenses),
            },
            message="Budget summary retrieved successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error retrieving budget: %s", e)
        return error_response(f"Failed to retrieve budget: {str(e)}", status=500)


@budget_bp.route("/budget", methods=["POST"])
@budget_bp.route("/budget/expenses", methods=["POST"])
@require_auth
def add_expense():
    """
    Add manual expense entry for a trip.
    """
    try:
        user_id = g.user_id
        body = request.get_json(silent=True)

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        title = body.get("title") or body.get("description")
        if not title:
            return error_response("Field 'title' or 'description' is required.", status=400)

        amount = body.get("amount")
        if amount is None:
            return error_response("Field 'amount' is required.", status=400)

        try:
            amount_val = float(amount)
            if amount_val <= 0:
                return error_response("Amount must be greater than zero.", status=400)
        except ValueError:
            return error_response("Amount must be a valid number.", status=400)

        trip_id = (body.get("trip_id") or body.get("tripId") or "").strip()
        db = get_db()
        if db is not None and trip_id:
            verify_trip_ownership(db, trip_id, user_id)

        category = body.get("category") or "Other"
        date_str = body.get("date") or ""
        currency = body.get("currency") or "INR"
        notes = body.get("notes") or ""

        expense_doc = {
            "user_id": user_id,
            "trip_id": trip_id,
            "title": title,
            "description": title,
            "amount": amount_val,
            "category": category,
            "date": date_str,
            "currency": currency,
            "notes": notes,
        }
        expense_doc = add_timestamps(expense_doc, is_update=False)

        if db is not None:
            doc_ref = db.collection("budget").document()
            doc_ref.set(expense_doc)
            expense_doc["id"] = doc_ref.id
        else:
            expense_doc["id"] = "mock_expense_id"

        return success_response(
            data=expense_doc,
            message="Expense added successfully",
            status=201,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error adding expense: %s", e)
        return error_response(f"Failed to add expense: {str(e)}", status=500)
