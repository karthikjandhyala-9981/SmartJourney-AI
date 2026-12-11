import logging
from flask import Blueprint, g, request, send_file

from app.middleware.auth import require_auth
from app.services.booking_service import (
    BookingError,
    build_booking_payload,
    compute_bookings_summary,
    filter_and_sort_bookings,
    list_user_bookings,
    list_user_trips,
    normalize_booking_record,
    verify_trip_ownership,
)
from app.services.pdf_service import generate_booking_pdf
from app.utils.firestore import get_db
from app.utils.response import error_response, success_response

logger = logging.getLogger(__name__)

bookings_bp = Blueprint("bookings", __name__, url_prefix="/api")


def _get_owned_booking(db, booking_id: str, user_id: str) -> tuple:
    """Fetch booking document ref & dict after verifying existence and ownership."""
    if db is None:
        raise BookingError("Database unavailable.", status_code=503)
    doc_ref = db.collection("bookings").document(booking_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise BookingError("Booking not found.", status_code=404)
    raw_data = doc.to_dict() or {}
    if raw_data.get("user_id") != user_id:
        raise BookingError("Access forbidden: You do not own this booking.", status_code=403)
    raw_data["id"] = doc.id
    return doc_ref, raw_data


@bookings_bp.route("/bookings", methods=["GET"])
@require_auth
def list_bookings():
    """
    List authenticated user's bookings with optional filters:
    - trip_id, booking_type/type, status, q/search, date_from/start_date, date_to/end_date, sort_by, order
    """
    try:
        user_id = g.user_id
        db = get_db()
        if db is None:
            return error_response("Database unavailable.", status=503)

        all_bookings = list_user_bookings(user_id, db=db)
        filtered = filter_and_sort_bookings(all_bookings, request.args)

        return success_response(
            data=filtered,
            message="Bookings retrieved successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error retrieving bookings: %s", type(e).__name__)
        return error_response("Failed to retrieve bookings.", status=500)


@bookings_bp.route("/bookings", methods=["POST"])
@require_auth
def create_booking():
    """Create a validated booking record for the authenticated user."""
    try:
        user_id = g.user_id
        body = request.get_json(silent=True)
        db = get_db()
        if db is None:
            return error_response("Database unavailable.", status=503)

        payload = build_booking_payload(body, user_id=user_id, db=db)
        doc_ref = db.collection("bookings").document()
        doc_ref.set(payload)
        created = normalize_booking_record(doc_ref.id, payload)

        return success_response(
            data=created,
            message="Booking saved successfully",
            status=201,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error creating booking: %s", type(e).__name__)
        return error_response("Failed to save booking.", status=500)


@bookings_bp.route("/bookings/summary", methods=["GET"])
@require_auth
def get_bookings_summary():
    """
    Compute booking statistics and INR budget breakdown from user's Firestore records.
    Optional query parameter: trip_id.
    """
    try:
        user_id = g.user_id
        trip_id = (request.args.get("trip_id") or request.args.get("tripId") or "").strip()
        db = get_db()
        if db is None:
            return error_response("Database unavailable.", status=503)

        if trip_id:
            verify_trip_ownership(db, trip_id, user_id)

        bookings = list_user_bookings(user_id, db=db)
        trips = list_user_trips(user_id, db=db)
        summary = compute_bookings_summary(bookings, trips=trips, trip_id=trip_id or None)

        return success_response(
            data=summary,
            message="Booking summary retrieved successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error computing booking summary: %s", type(e).__name__)
        return error_response("Failed to compute booking summary.", status=500)


@bookings_bp.route("/bookings/trip/<trip_id>", methods=["GET"])
@require_auth
def get_trip_bookings(trip_id):
    """
    Retrieve a trip's bookings and budget summary after verifying trip ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()
        if db is None:
            return error_response("Database unavailable.", status=503)

        trip_data = verify_trip_ownership(db, trip_id, user_id)
        all_bookings = list_user_bookings(user_id, db=db)
        trip_bookings = filter_and_sort_bookings(all_bookings, {"trip_id": trip_id, "sort_by": "journey_date", "order": "asc"})
        summary = compute_bookings_summary(all_bookings, trips=[trip_data], trip_id=trip_id)

        return success_response(
            data={
                "trip": trip_data,
                "bookings": trip_bookings,
                "summary": summary,
            },
            message="Trip bookings retrieved successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error retrieving trip bookings for %s: %s", trip_id, type(e).__name__)
        return error_response("Failed to retrieve trip bookings.", status=500)


@bookings_bp.route("/bookings/<booking_id>", methods=["GET"])
@require_auth
def get_booking(booking_id):
    """Retrieve a single booking record owned by the authenticated user."""
    try:
        user_id = g.user_id
        db = get_db()
        _, raw_data = _get_owned_booking(db, booking_id, user_id)
        return success_response(
            data=normalize_booking_record(booking_id, raw_data),
            message="Booking retrieved successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error retrieving booking %s: %s", booking_id, type(e).__name__)
        return error_response("Failed to retrieve booking.", status=500)


@bookings_bp.route("/bookings/<booking_id>", methods=["PUT"])
@require_auth
def update_booking(booking_id):
    """Update a booking record owned by the authenticated user."""
    try:
        user_id = g.user_id
        body = request.get_json(silent=True)
        db = get_db()
        doc_ref, existing_data = _get_owned_booking(db, booking_id, user_id)

        payload = build_booking_payload(body, user_id=user_id, db=db, existing_doc=existing_data)
        doc_ref.update(payload)
        updated = normalize_booking_record(booking_id, payload)

        return success_response(
            data=updated,
            message="Booking updated successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error updating booking %s: %s", booking_id, type(e).__name__)
        return error_response("Failed to update booking.", status=500)


@bookings_bp.route("/bookings/<booking_id>", methods=["DELETE"])
@require_auth
def delete_booking(booking_id):
    """Delete a booking record owned by the authenticated user."""
    try:
        user_id = g.user_id
        db = get_db()
        doc_ref, _ = _get_owned_booking(db, booking_id, user_id)
        doc_ref.delete()

        return success_response(
            data={"id": booking_id},
            message="Booking deleted successfully",
            status=200,
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error deleting booking %s: %s", booking_id, type(e).__name__)
        return error_response("Failed to delete booking.", status=500)


@bookings_bp.route("/bookings/<booking_id>/pdf", methods=["GET"])
@require_auth
def download_booking_pdf(booking_id):
    """Generate and return an in-memory PDF summary for an owned booking."""
    try:
        user_id = g.user_id
        db = get_db()
        _, raw_data = _get_owned_booking(db, booking_id, user_id)
        booking = normalize_booking_record(booking_id, raw_data)

        trip_data = None
        if booking.get("trip_id"):
            try:
                trip_data = verify_trip_ownership(db, booking["trip_id"], user_id)
            except BookingError:
                trip_data = None

        pdf_stream = generate_booking_pdf(booking, trip_data=trip_data)
        return send_file(
            pdf_stream,
            as_attachment=True,
            download_name=f"booking-{booking_id}.pdf",
            mimetype="application/pdf",
        )
    except BookingError as be:
        return error_response(be.message, status=be.status_code)
    except Exception as e:
        logger.error("Error generating booking PDF %s: %s", booking_id, type(e).__name__)
        return error_response("Failed to generate booking PDF.", status=500)
