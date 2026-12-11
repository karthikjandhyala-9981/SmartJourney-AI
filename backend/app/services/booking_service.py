import logging
import math
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

from app.utils.firestore import add_timestamps, get_db

logger = logging.getLogger(__name__)

VALID_BOOKING_TYPES = {
    "flight",
    "hotel",
    "train",
    "bus",
    "cab",
    "experience",
}

BOOKING_TYPE_ALIASES = {
    "flights": "flight",
    "air": "flight",
    "hotels": "hotel",
    "accommodation": "hotel",
    "stay": "hotel",
    "trains": "train",
    "rail": "train",
    "railway": "train",
    "buses": "bus",
    "cabs": "cab",
    "taxi": "cab",
    "local_transport": "cab",
    "transport": "cab",
    "experiences": "experience",
    "activity": "experience",
    "activities": "experience",
    "attraction": "experience",
    "attractions": "experience",
    "ticket": "experience",
    "tickets": "experience",
}

VALID_STATUSES = {
    "planned",
    "pending_confirmation",
    "confirmed",
    "completed",
    "cancelled",
}

STATUS_ALIASES = {
    "pending": "pending_confirmation",
    "pending confirmation": "pending_confirmation",
    "pending-confirmation": "pending_confirmation",
    "canceled": "cancelled",
}

VALID_CONFIRMATION_SOURCES = {
    "user_recorded",
    "provider_verified",
    "not_verified",
}

CONFIRMATION_SOURCE_ALIASES = {
    "user recorded": "user_recorded",
    "manual": "user_recorded",
    "provider verified": "provider_verified",
    "not verified": "not_verified",
    "unverified": "not_verified",
}

TRANSPORT_TYPES = {"flight", "train", "bus", "cab"}
ACCOMMODATION_TYPES = {"hotel"}
EXPERIENCE_TYPES = {"experience"}

# Sensitive keys that must never be stored in Firestore booking records
FORBIDDEN_DETAIL_KEYS = {
    "password",
    "passcode",
    "pin",
    "otp",
    "cvv",
    "cvc",
    "card_number",
    "cardnumber",
    "credit_card",
    "debit_card",
    "expiry",
    "bank_account",
    "aadhaar",
    "aadhar",
    "pan",
    "pan_number",
    "ssn",
    "passport_number",
    "license_number",
}


class BookingError(Exception):
    """Typed exception for booking validation, auth, and ownership errors."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def normalize_booking_type(raw_type: object) -> str:
    val = str(raw_type or "").strip().lower()
    if val in VALID_BOOKING_TYPES:
        return val
    if val in BOOKING_TYPE_ALIASES:
        return BOOKING_TYPE_ALIASES[val]
    raise BookingError(
        "Invalid booking_type. Must be one of: flight, hotel, train, bus, cab, experience.",
        status_code=400,
    )


def normalize_status(raw_status: object, default: str = "user_default") -> str:
    val = str(raw_status or "").strip().lower()
    if not val:
        return "planned" if default == "user_default" else default
    if val in VALID_STATUSES:
        return val
    if val in STATUS_ALIASES:
        return STATUS_ALIASES[val]
    raise BookingError(
        "Invalid status. Must be planned, pending_confirmation, confirmed, completed, or cancelled.",
        status_code=400,
    )


def normalize_confirmation_source(raw_source: object, status: str, allow_provider_verified: bool = False) -> str:
    val = str(raw_source or "").strip().lower()
    if not val:
        return "not_verified" if status == "planned" else "user_recorded"
    normalized = CONFIRMATION_SOURCE_ALIASES.get(val, val)
    if normalized not in VALID_CONFIRMATION_SOURCES:
        raise BookingError(
            "Invalid confirmation_source. Must be user_recorded, provider_verified, or not_verified.",
            status_code=400,
        )
    if normalized == "provider_verified" and not allow_provider_verified:
        return "user_recorded"
    return normalized


def validate_optional_date(raw_date: object, field_name: str) -> str:
    if raw_date is None or str(raw_date).strip() == "":
        return ""
    text = str(raw_date).strip()[:10]
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return text
    except ValueError as exc:
        raise BookingError(f"Invalid '{field_name}'. Expected YYYY-MM-DD date.", status_code=400) from exc


def validate_external_url(raw_url: object) -> str:
    if raw_url is None or str(raw_url).strip() == "":
        return ""
    url = str(raw_url).strip()
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise BookingError("External URL must be a valid http:// or https:// link.", status_code=400)
    return url


def parse_non_negative_amount(raw_amount: object, field_name: str = "amount") -> float:
    if raw_amount is None or raw_amount == "":
        return 0.0
    if isinstance(raw_amount, bool):
        raise BookingError(f"Field '{field_name}' must be a valid non-negative number.", status_code=400)
    try:
        num = float(raw_amount)
    except (TypeError, ValueError) as exc:
        raise BookingError(f"Field '{field_name}' must be a valid non-negative number.", status_code=400) from exc
    if not math.isfinite(num) or num < 0:
        raise BookingError(f"Field '{field_name}' cannot be negative.", status_code=400)
    return round(num, 2)


def parse_passenger_count(raw_count: object) -> int:
    if raw_count is None or raw_count == "":
        return 1
    if isinstance(raw_count, bool):
        raise BookingError("Field 'passenger_count' must be a positive integer.", status_code=400)
    try:
        count = int(raw_count)
    except (TypeError, ValueError) as exc:
        raise BookingError("Field 'passenger_count' must be a positive integer.", status_code=400) from exc
    if count < 1 or count > 50:
        raise BookingError("Field 'passenger_count' must be between 1 and 50.", status_code=400)
    return count


def sanitize_details(details: object) -> dict:
    """Recursively sanitize nested details dictionary and strip forbidden sensitive keys."""
    if details is None:
        return {}
    if not isinstance(details, dict):
        raise BookingError("Field 'details' must be a JSON object.", status_code=400)

    cleaned = {}
    for key, value in details.items():
        key_str = str(key).strip()
        key_norm = re.sub(r"[^a-z0-9_]", "", key_str.lower())
        if not key_str or key_norm in FORBIDDEN_DETAIL_KEYS:
            continue
        if isinstance(value, dict):
            cleaned[key_str] = sanitize_details(value)
        elif isinstance(value, list):
            cleaned[key_str] = [str(item)[:300] if not isinstance(item, (int, float, bool)) else item for item in value[:20]]
        elif isinstance(value, (int, float, bool)) or value is None:
            cleaned[key_str] = value
        else:
            cleaned[key_str] = str(value).strip()[:500]
    return cleaned


def mask_reference(reference: str) -> str:
    """Mask booking reference for compact card display while keeping last 4 characters visible."""
    ref = (reference or "").strip()
    if not ref:
        return ""
    if len(ref) <= 4:
        return "••••"
    return ("•" * min(len(ref) - 4, 6)) + ref[-4:]


def normalize_booking_record(doc_id: str, raw_doc: dict) -> dict:
    """
    Normalize a Firestore booking document (supporting both legacy and upgraded schemas)
    into a consistent API shape.
    """
    raw_doc = dict(raw_doc or {})
    raw_type = raw_doc.get("booking_type") or raw_doc.get("type") or "experience"
    try:
        booking_type = normalize_booking_type(raw_type)
    except BookingError:
        booking_type = "experience"

    raw_status = raw_doc.get("status") or "planned"
    try:
        status = normalize_status(raw_status)
    except BookingError:
        status = "planned"

    confirmation_source = raw_doc.get("confirmation_source")
    if confirmation_source not in VALID_CONFIRMATION_SOURCES:
        confirmation_source = "not_verified" if status == "planned" else "user_recorded"

    details = raw_doc.get("details") if isinstance(raw_doc.get("details"), dict) else {}
    booking_reference = str(
        raw_doc.get("booking_reference")
        or raw_doc.get("reference")
        or raw_doc.get("confirmation_code")
        or raw_doc.get("confirmation")
        or ""
    ).strip()
    provider_name = str(raw_doc.get("provider_name") or raw_doc.get("provider") or "").strip()
    start_date = str(raw_doc.get("start_date") or raw_doc.get("date") or "").strip()
    end_date = str(raw_doc.get("end_date") or "").strip()
    amount = float(raw_doc.get("amount") or 0.0)
    non_refundable_cost = float(
        raw_doc.get("non_refundable_cost")
        or details.get("non_refundable_cost")
        or 0.0
    )

    normalized = {
        "id": doc_id or raw_doc.get("id") or "",
        "user_id": raw_doc.get("user_id", ""),
        "trip_id": raw_doc.get("trip_id", ""),
        "booking_type": booking_type,
        "type": booking_type,
        "provider_name": provider_name,
        "provider": provider_name,
        "title": str(raw_doc.get("title") or "").strip() or f"{booking_type.title()} Reservation",
        "origin": str(raw_doc.get("origin") or details.get("origin") or "").strip(),
        "destination": str(raw_doc.get("destination") or details.get("destination") or "").strip(),
        "booking_reference": booking_reference,
        "reference": booking_reference,
        "masked_reference": mask_reference(booking_reference),
        "start_date": start_date,
        "date": start_date,
        "end_date": end_date,
        "passenger_count": int(raw_doc.get("passenger_count") or details.get("passenger_count") or 1),
        "amount": round(amount, 2),
        "non_refundable_cost": round(max(0.0, non_refundable_cost), 2),
        "currency": str(raw_doc.get("currency") or "INR").strip().upper() or "INR",
        "status": status,
        "confirmation_source": confirmation_source,
        "external_url": str(raw_doc.get("external_url") or "").strip(),
        "notes": str(raw_doc.get("notes") or "").strip(),
        "details": details,
        "created_at": raw_doc.get("created_at", ""),
        "updated_at": raw_doc.get("updated_at", ""),
    }
    return normalized


def verify_trip_ownership(db, trip_id: str, user_id: str) -> dict:
    """Verify that trip_id exists in Firestore and belongs to user_id."""
    if not trip_id:
        return {}
    if db is None:
        return {}

    trip_doc = db.collection("trips").document(trip_id).get()
    if not trip_doc.exists:
        raise BookingError("Associated trip not found.", status_code=404)
    trip_data = trip_doc.to_dict() or {}
    if trip_data.get("user_id") != user_id:
        raise BookingError("Access forbidden: You do not own the selected trip.", status_code=403)
    trip_data["id"] = trip_doc.id
    return trip_data


def build_booking_payload(body: dict, user_id: str, db=None, existing_doc: dict = None) -> dict:
    """
    Validate and build a Firestore booking payload for creation or update.
    Enforces trip ownership and strips sensitive fields.
    """
    if not isinstance(body, dict):
        raise BookingError("Invalid request payload. Expected JSON object.", status_code=400)

    is_update = existing_doc is not None
    base = normalize_booking_record(existing_doc.get("id", ""), existing_doc) if existing_doc else {}

    raw_type = body.get("booking_type") or body.get("type") or base.get("booking_type")
    if not raw_type:
        raise BookingError("Field 'booking_type' is required.", status_code=400)
    booking_type = normalize_booking_type(raw_type)

    title = str(
        body.get("title")
        if "title" in body
        else (body.get("name") or base.get("title") or "")
    ).strip()
    if not title:
        raise BookingError("Field 'title' is required.", status_code=400)

    status_input = body.get("status") if "status" in body else base.get("status", "planned")
    status = normalize_status(status_input)

    raw_source = (
        body.get("confirmation_source")
        if "confirmation_source" in body
        else (None if "status" in body and not is_update else base.get("confirmation_source"))
    )
    # Only allow provider_verified when explicitly backed by an authorized verification flag
    allow_verified = bool(body.get("_provider_verified_internal"))
    confirmation_source = normalize_confirmation_source(raw_source, status, allow_provider_verified=allow_verified)

    start_date_raw = body.get("start_date") if "start_date" in body else body.get("date", base.get("start_date", ""))
    end_date_raw = body.get("end_date") if "end_date" in body else base.get("end_date", "")
    start_date = validate_optional_date(start_date_raw, "start_date")
    end_date = validate_optional_date(end_date_raw, "end_date")
    if start_date and end_date and end_date < start_date:
        raise BookingError("End/check-out date must be on or after start/check-in date.", status_code=400)

    trip_id = str(
        body.get("trip_id")
        if "trip_id" in body
        else (body.get("tripId") if "tripId" in body else base.get("trip_id", ""))
    ).strip()
    if trip_id:
        verify_trip_ownership(db, trip_id, user_id)

    provider_name = str(
        body.get("provider_name")
        if "provider_name" in body
        else (body.get("provider") if "provider" in body else base.get("provider_name", ""))
    ).strip()
    origin = str(body.get("origin") if "origin" in body else base.get("origin", "")).strip()
    destination = str(body.get("destination") if "destination" in body else base.get("destination", "")).strip()
    booking_reference = str(
        body.get("booking_reference")
        if "booking_reference" in body
        else (
            body.get("reference")
            if "reference" in body
            else (body.get("confirmation_code") or base.get("booking_reference", ""))
        )
    ).strip()

    passenger_count = parse_passenger_count(
        body.get("passenger_count")
        if "passenger_count" in body
        else (body.get("passengers") if "passengers" in body else base.get("passenger_count", 1))
    )
    amount = parse_non_negative_amount(
        body.get("amount") if "amount" in body else base.get("amount", 0.0),
        field_name="amount",
    )
    details_raw = body.get("details") if "details" in body else base.get("details", {})
    details = sanitize_details(details_raw)

    non_refundable_raw = (
        body.get("non_refundable_cost")
        if "non_refundable_cost" in body
        else details.get("non_refundable_cost", base.get("non_refundable_cost", 0.0))
    )
    non_refundable_cost = parse_non_negative_amount(non_refundable_raw, field_name="non_refundable_cost")
    if status == "cancelled" and non_refundable_cost > 0:
        details["non_refundable_cost"] = non_refundable_cost
    elif status != "cancelled":
        non_refundable_cost = 0.0
        details.pop("non_refundable_cost", None)

    currency = str(body.get("currency") if "currency" in body else base.get("currency", "INR")).strip().upper() or "INR"
    external_url = validate_external_url(
        body.get("external_url") if "external_url" in body else base.get("external_url", "")
    )
    notes = str(body.get("notes") if "notes" in body else base.get("notes", "")).strip()[:1000]

    payload = {
        "user_id": user_id,
        "trip_id": trip_id,
        "booking_type": booking_type,
        "type": booking_type,
        "provider_name": provider_name,
        "provider": provider_name,
        "title": title,
        "origin": origin,
        "destination": destination,
        "booking_reference": booking_reference,
        "reference": booking_reference,
        "start_date": start_date,
        "date": start_date,
        "end_date": end_date,
        "passenger_count": passenger_count,
        "amount": amount,
        "non_refundable_cost": non_refundable_cost,
        "currency": currency,
        "status": status,
        "confirmation_source": confirmation_source,
        "external_url": external_url,
        "notes": notes,
        "details": details,
    }
    return add_timestamps(payload, is_update=is_update)


def effective_actual_expense(booking: dict) -> float:
    """
    Return the user-recorded actual expense contributed by a booking.
    - 'planned' estimates are excluded from actual expenses.
    - 'cancelled' bookings are excluded unless a non-refundable cost is recorded.
    """
    status = booking.get("status", "planned")
    if status == "cancelled":
        return round(max(0.0, float(booking.get("non_refundable_cost") or 0.0)), 2)
    if status == "planned":
        return 0.0
    return round(max(0.0, float(booking.get("amount") or 0.0)), 2)


def effective_estimated_expense(booking: dict) -> float:
    """Return estimated expense for planned (unbooked) reservations."""
    if booking.get("status") == "planned":
        return round(max(0.0, float(booking.get("amount") or 0.0)), 2)
    return 0.0


def compute_bookings_summary(bookings: list, trips: list = None, trip_id: str = None, today_str: str = None) -> dict:
    """
    Aggregate dashboard statistics and budget breakdowns from actual Firestore records.
    """
    today = today_str or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    trips = trips or []

    if trip_id:
        relevant_bookings = [b for b in bookings if b.get("trip_id") == trip_id]
        relevant_trips = [t for t in trips if t.get("id") == trip_id]
    else:
        relevant_bookings = list(bookings)
        relevant_trips = list(trips)

    total_bookings = len(relevant_bookings)
    upcoming_reservations = 0
    confirmed_bookings = 0
    completed_bookings = 0
    cancelled_bookings = 0

    estimated_reservation_expenses = 0.0
    actual_booking_expenses = 0.0
    transportation_expenses = 0.0
    accommodation_expenses = 0.0
    experience_expenses = 0.0

    category_counts = {t: 0 for t in VALID_BOOKING_TYPES}

    for b in relevant_bookings:
        b_type = b.get("booking_type") or b.get("type") or "experience"
        if b_type in category_counts:
            category_counts[b_type] += 1

        status = b.get("status", "planned")
        start_date = b.get("start_date") or b.get("date") or ""

        if status == "confirmed":
            confirmed_bookings += 1
        elif status == "completed":
            completed_bookings += 1
        elif status == "cancelled":
            cancelled_bookings += 1

        if status != "cancelled" and status != "completed":
            if not start_date or start_date >= today:
                upcoming_reservations += 1

        est_amt = effective_estimated_expense(b)
        act_amt = effective_actual_expense(b)
        estimated_reservation_expenses += est_amt
        actual_booking_expenses += act_amt

        if b_type in TRANSPORT_TYPES:
            transportation_expenses += act_amt
        elif b_type in ACCOMMODATION_TYPES:
            accommodation_expenses += act_amt
        else:
            experience_expenses += act_amt

    original_trip_budget = round(
        sum(float(t.get("budget") or t.get("total_budget") or 0.0) for t in relevant_trips),
        2,
    )
    actual_booking_expenses = round(actual_booking_expenses, 2)
    estimated_reservation_expenses = round(estimated_reservation_expenses, 2)
    remaining_budget = round(original_trip_budget - actual_booking_expenses, 2)

    currency = "INR"
    if relevant_trips:
        currency = str(relevant_trips[0].get("currency") or "INR").upper()

    return {
        "trip_id": trip_id or "",
        "total_bookings": total_bookings,
        "upcoming_reservations": upcoming_reservations,
        "confirmed_bookings": confirmed_bookings,
        "completed_bookings": completed_bookings,
        "cancelled_bookings": cancelled_bookings,
        "total_booking_expenses": actual_booking_expenses,
        "actual_booking_expenses": actual_booking_expenses,
        "estimated_reservation_expenses": estimated_reservation_expenses,
        "transportation_expenses": round(transportation_expenses, 2),
        "accommodation_expenses": round(accommodation_expenses, 2),
        "experience_expenses": round(experience_expenses, 2),
        "original_trip_budget": original_trip_budget,
        "remaining_budget": remaining_budget,
        "currency": currency,
        "category_counts": category_counts,
    }


def filter_and_sort_bookings(bookings: list, params: dict) -> list:
    """Apply category, status, trip, date-range, search query, and sort filters."""
    trip_id = (params.get("trip_id") or params.get("tripId") or "").strip()
    raw_type = (params.get("booking_type") or params.get("type") or "").strip()
    raw_status = (params.get("status") or "").strip()
    search_q = (params.get("q") or params.get("search") or "").strip().lower()
    date_from = (params.get("date_from") or params.get("start_date") or "").strip()
    date_to = (params.get("date_to") or params.get("end_date") or "").strip()
    sort_by = (params.get("sort_by") or "journey_date").strip().lower()
    order = (params.get("order") or "desc").strip().lower()

    target_type = normalize_booking_type(raw_type) if raw_type and raw_type.lower() != "all" else None
    target_status = normalize_status(raw_status) if raw_status and raw_status.lower() != "all" else None

    filtered = []
    for b in bookings:
        if trip_id and b.get("trip_id") != trip_id:
            continue
        if target_type and b.get("booking_type") != target_type:
            continue
        if target_status and b.get("status") != target_status:
            continue
        b_date = b.get("start_date") or b.get("date") or ""
        if date_from and b_date and b_date < date_from:
            continue
        if date_to and b_date and b_date > date_to:
            continue
        if search_q:
            haystack = " ".join([
                b.get("title", ""),
                b.get("provider_name", ""),
                b.get("booking_reference", ""),
                b.get("origin", ""),
                b.get("destination", ""),
                b.get("notes", ""),
            ]).lower()
            if search_q not in haystack:
                continue
        filtered.append(b)

    reverse = order != "asc"
    if sort_by in ("booking_date", "created_at"):
        filtered.sort(key=lambda x: x.get("created_at") or "", reverse=reverse)
    else:
        filtered.sort(key=lambda x: (x.get("start_date") or x.get("created_at") or ""), reverse=reverse)

    return filtered


def list_user_bookings(user_id: str, db=None) -> list:
    """Fetch and normalize all booking documents owned by user_id."""
    if db is None:
        db = get_db()
    if db is None:
        return []

    records = []
    for doc in db.collection("bookings").where("user_id", "==", user_id).stream():
        records.append(normalize_booking_record(doc.id, doc.to_dict()))
    return records


def list_user_trips(user_id: str, db=None) -> list:
    """Fetch all trip documents owned by user_id."""
    if db is None:
        db = get_db()
    if db is None:
        return []

    trips = []
    for doc in db.collection("trips").where("user_id", "==", user_id).stream():
        t = doc.to_dict() or {}
        t["id"] = doc.id
        trips.append(t)
    return trips
