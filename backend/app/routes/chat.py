import logging
import uuid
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
from app.utils.firestore import get_db, add_timestamps, get_user_doc
from config import config

logger = logging.getLogger(__name__)

chat_bp = Blueprint("chat", __name__, url_prefix="/api")

BOOKING_KEYWORDS = (
    "booking",
    "bookings",
    "reservation",
    "reservations",
    "hotel",
    "accommodation",
    "stay",
    "flight",
    "train",
    "bus",
    "cab",
    "ticket",
    "budget",
    "economical",
    "remaining",
    "transport",
    "upcoming",
)


def _should_attach_booking_context(message: str, context: dict) -> bool:
    if isinstance(context, dict) and context.get("mode") == "booking_assistant":
        return True
    lowered = (message or "").lower()
    return any(kw in lowered for kw in BOOKING_KEYWORDS)


def _build_user_booking_context(user_id: str, db, incoming_context: dict = None) -> dict:
    """
    Retrieve authenticated user's trips, bookings, and INR budget summary for the AI Booking Assistant.
    Never exposes credentials, raw secrets, or another user's records.
    """
    if db is None:
        return {}

    trip_id = ""
    if isinstance(incoming_context, dict):
        trip_id = str(incoming_context.get("trip_id") or incoming_context.get("tripId") or "").strip()

    trips = list_user_trips(user_id, db=db)
    if trip_id:
        try:
            verify_trip_ownership(db, trip_id, user_id)
        except BookingError:
            trip_id = ""

    bookings = list_user_bookings(user_id, db=db)
    summary = compute_bookings_summary(bookings, trips=trips, trip_id=trip_id or None)

    compact_trips = [
        {
            "id": t.get("id"),
            "title": t.get("title") or t.get("destination"),
            "origin": t.get("origin", ""),
            "destination": t.get("destination", ""),
            "start_date": t.get("start_date") or t.get("startDate") or "",
            "end_date": t.get("end_date") or t.get("endDate") or "",
            "travelers": t.get("travelers", 1),
            "transport": t.get("transport", ""),
            "budget": t.get("budget") or t.get("total_budget") or 0,
            "currency": t.get("currency") or "INR",
        }
        for t in trips[:5]
    ]

    relevant_bookings = [b for b in bookings if not trip_id or b.get("trip_id") == trip_id]
    relevant_bookings.sort(key=lambda x: x.get("start_date") or x.get("created_at") or "")
    compact_bookings = [
        {
            "booking_type": b.get("booking_type"),
            "title": b.get("title"),
            "provider_name": b.get("provider_name"),
            "origin": b.get("origin"),
            "destination": b.get("destination"),
            "start_date": b.get("start_date"),
            "end_date": b.get("end_date"),
            "amount": b.get("amount"),
            "currency": b.get("currency"),
            "status": b.get("status"),
            "confirmation_source": b.get("confirmation_source"),
            "reference_masked": b.get("masked_reference"),
        }
        for b in relevant_bookings[:10]
    ]

    return {
        "selected_trip_id": trip_id or None,
        "trips": compact_trips,
        "booking_summary": summary,
        "bookings": compact_bookings,
    }


def _generate_assistant_response(message: str, user_name: str, context: dict = None) -> str:
    """
    Generate an intelligent AI response for travel and booking inquiries.
    """
    if config.OPENAI_API_KEY:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=config.OPENAI_API_KEY, base_url=config.AI_BASE_URL, timeout=25, max_retries=0)
            system_prompt = (
                f"You are the SmartJourney AI Travel & Booking Assistant for {user_name}. "
                "Provide practical, concise travel recommendations, budget guidance in INR, and reservation prep advice. "
                "Use only the authenticated user's trips, booking records, and budget data provided in Context when answering personal booking/budget questions. "
                "IMPORTANT: Never invent live ticket prices, real-time seat/room availability, or claim that a reservation is confirmed with an external provider. "
                "Clearly note when figures are estimates or user-recorded summaries. "
                f"Context: {context or {}}"
            )
            req_kwargs = {
                "model": config.OPENAI_MODEL,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message},
                ],
                "max_completion_tokens": 900,
                "temperature": 0.6,
            }
            if "gpt-oss" in (config.OPENAI_MODEL or "").lower():
                req_kwargs["reasoning_effort"] = "low"

            try:
                completion = client.chat.completions.create(**req_kwargs)
            except Exception as first_err:
                if "reasoning_effort" in str(first_err).lower() or "max_completion_tokens" in str(first_err).lower():
                    req_kwargs.pop("reasoning_effort", None)
                    tok = req_kwargs.pop("max_completion_tokens", 900)
                    req_kwargs["max_tokens"] = tok
                    completion = client.chat.completions.create(**req_kwargs)
                else:
                    raise
            return (completion.choices[0].message.content or "").strip() or "I am ready to help with your travel and reservation questions."
        except Exception as e:
            logger.warning("OpenAI chat completion failed: %s", type(e).__name__)

    raise RuntimeError("AI assistant unavailable. Check AI configuration or quota.")


@chat_bp.route("/chat", methods=["POST"])
@chat_bp.route("/chat/message", methods=["POST"])
@require_auth
def send_chat_message():
    """
    Send a message to the AI Travel Assistant and receive an AI response.
    Stores the conversation in Firestore under user_id.
    """
    try:
        user_id = g.user_id
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object with 'message'.", status=400)

        message_text = (body.get("message") or "").strip()
        if not message_text:
            return error_response("Field 'message' cannot be empty.", status=400)

        session_id = body.get("sessionId") or body.get("session_id") or body.get("conversation_id")
        if not session_id:
            session_id = str(uuid.uuid4())

        context = body.get("context") or {}

        # User display name for personalized greeting
        user_profile = get_user_doc(user_id) or {}
        user_name = user_profile.get("displayName") or (g.user_email.split("@")[0] if g.user_email else "Traveler")

        db = get_db()
        if db is None:
            return error_response("Database unavailable", status=503)
        existing = db.collection("chat_conversations").document(session_id).get()
        if existing.exists and existing.to_dict().get("user_id") != user_id:
            return error_response("Forbidden", status=403)
        if existing.exists:
            context = {
                **(context if isinstance(context, dict) else {}),
                "history": existing.to_dict().get("messages", [])[-8:],
            }
        if _should_attach_booking_context(message_text, context):
            booking_ctx = _build_user_booking_context(user_id, db, incoming_context=context)
            context = {
                **(context if isinstance(context, dict) else {}),
                **booking_ctx,
            }
        # Generate AI response
        ai_reply = _generate_assistant_response(message_text, user_name, context=context)

        # Persist conversation to Firestore
        db = get_db()
        now_ts = add_timestamps({})["created_at"]

        user_msg = {
            "id": str(uuid.uuid4())[:8],
            "role": "user",
            "content": message_text,
            "timestamp": now_ts
        }
        assistant_msg = {
            "id": str(uuid.uuid4())[:8],
            "role": "assistant",
            "content": ai_reply,
            "timestamp": now_ts
        }

        if db is not None:
            conv_ref = db.collection("chat_conversations").document(session_id)
            doc_snap = conv_ref.get()

            if doc_snap.exists:
                conv_data = doc_snap.to_dict()
                messages = conv_data.get("messages", [])
                if conv_data.get("user_id") != user_id:
                    return error_response("Forbidden", status=403)
                messages.extend([user_msg, assistant_msg])
                conv_ref.update(add_timestamps({
                    "messages": messages,
                    "last_message": ai_reply,
                    "updated_at": now_ts
                }, is_update=True))
            else:
                conv_ref.set(add_timestamps({
                    "user_id": user_id,
                    "session_id": session_id,
                    "title": message_text[:40] + ("..." if len(message_text) > 40 else ""),
                    "messages": [user_msg, assistant_msg],
                    "last_message": ai_reply
                }))

        return success_response(
            data={
                "sessionId": session_id,
                "session_id": session_id,
                "message": ai_reply,
                "response": ai_reply,
                "user_message": user_msg,
                "assistant_message": assistant_msg
            },
            message="Message processed successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error processing chat message: %s", e)
        return error_response("Chat unavailable. Check configuration or quota.", status=500)


@chat_bp.route("/chat/history", methods=["GET"])
@require_auth
def get_chat_history():
    """
    Get user's chat conversations and messages.
    Supports optional query param sessionId to retrieve specific session.
    Filtered by g.user_id.
    """
    try:
        user_id = g.user_id
        session_id = request.args.get("sessionId") or request.args.get("session_id")
        db = get_db()

        if db is None:
            return success_response(data={"conversations": [], "messages": []})

        if session_id:
            conv_ref = db.collection("chat_conversations").document(session_id)
            doc = conv_ref.get()
            if doc.exists:
                data = doc.to_dict()
                if data.get("user_id") == user_id:
                    data["id"] = doc.id
                    return success_response(data=data, message="Chat session retrieved successfully")
            return success_response(data={"messages": []})

        # List all conversations for user
        convs = []
        for doc in db.collection("chat_conversations").where("user_id", "==", user_id).stream():
            d = doc.to_dict()
            d["id"] = doc.id
            convs.append(d)

        convs.sort(key=lambda x: x.get("updated_at") or x.get("created_at") or "", reverse=True)

        return success_response(
            data={"conversations": convs},
            message="Chat history retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving chat history: %s", e)
        return error_response(f"Failed to retrieve chat history: {str(e)}", status=500)


@chat_bp.route("/chat/history/<conv_id>", methods=["DELETE"])
@chat_bp.route("/chat/clear", methods=["POST"])
@require_auth
def clear_chat_conversation(conv_id=None):
    """
    Clear a chat conversation. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        target_id = conv_id
        if not target_id and request.is_json:
            body = request.get_json(silent=True) or {}
            target_id = body.get("sessionId") or body.get("session_id") or body.get("conv_id")

        if not target_id:
            return error_response("Conversation ID is required to clear chat.", status=400)

        if db is not None:
            doc_ref = db.collection("chat_conversations").document(target_id)
            doc = doc_ref.get()
            if doc.exists:
                conv_data = doc.to_dict()
                if conv_data.get("user_id") != user_id:
                    return error_response("Access forbidden: You do not own this chat session", status=403)
                doc_ref.delete()

        return success_response(
            data={"session_id": target_id},
            message="Chat conversation cleared successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error clearing chat conversation: %s", e)
        return error_response(f"Failed to clear conversation: {str(e)}", status=500)
