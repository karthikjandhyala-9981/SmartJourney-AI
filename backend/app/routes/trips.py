import io
import logging
from datetime import datetime
from flask import Blueprint, request, g, send_file
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.utils.firestore import get_db, add_timestamps

logger = logging.getLogger(__name__)

trips_bp = Blueprint("trips", __name__, url_prefix="/api")


def _generate_trip_pdf(trip_data: dict) -> io.BytesIO:
    """
    Generate a styled PDF summary of a trip itinerary using ReportLab.
    """
    buffer = io.BytesIO()

    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib import colors

        doc = SimpleDocTemplate(
            buffer,
            pagesize=letter,
            rightMargin=40,
            leftMargin=40,
            topMargin=40,
            bottomMargin=40
        )
        styles = getSampleStyleSheet()

        # Custom styles
        title_style = ParagraphStyle(
            "TripTitle",
            parent=styles["Heading1"],
            fontSize=24,
            leading=28,
            textColor=colors.HexColor("#1A365D"),
            spaceAfter=6
        )
        subtitle_style = ParagraphStyle(
            "TripSubtitle",
            parent=styles["Normal"],
            fontSize=12,
            leading=16,
            textColor=colors.HexColor("#4A5568"),
            spaceAfter=15
        )
        heading2_style = ParagraphStyle(
            "Heading2Custom",
            parent=styles["Heading2"],
            fontSize=16,
            leading=20,
            textColor=colors.HexColor("#2B6CB0"),
            spaceBefore=12,
            spaceAfter=6
        )
        day_title_style = ParagraphStyle(
            "DayTitle",
            parent=styles["Heading3"],
            fontSize=13,
            leading=16,
            textColor=colors.HexColor("#2D3748"),
            spaceBefore=8,
            spaceAfter=4
        )
        body_style = ParagraphStyle(
            "BodyCustom",
            parent=styles["BodyText"],
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#2D3748")
        )
        meta_style = ParagraphStyle(
            "MetaCustom",
            parent=styles["Normal"],
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#718096")
        )

        elements = []

        # Header Title
        title = trip_data.get("title") or f"Trip to {trip_data.get('destination', 'Destination')}"
        elements.append(Paragraph(title, title_style))

        # Destination & Dates Subtitle
        dest = trip_data.get("destination", "Unknown")
        start = trip_data.get("start_date") or trip_data.get("startDate") or "TBD"
        end = trip_data.get("end_date") or trip_data.get("endDate") or "TBD"
        status = (trip_data.get("status") or "Upcoming").capitalize()
        budget = trip_data.get("budget") or trip_data.get("total_budget") or 0
        currency = trip_data.get("currency") or "INR"

        elements.append(Paragraph(
            f"<b>Destination:</b> {dest} &nbsp;|&nbsp; <b>Dates:</b> {start} to {end} &nbsp;|&nbsp; "
            f"<b>Status:</b> {status} &nbsp;|&nbsp; <b>Budget:</b> {currency} {budget}",
            subtitle_style
        ))
        elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#CBD5E0"), spaceAfter=15))

        # Summary section if present
        summary = trip_data.get("summary")
        if summary:
            elements.append(Paragraph("<b>Overview:</b>", day_title_style))
            elements.append(Paragraph(summary, body_style))
            elements.append(Spacer(1, 10))

        # Itinerary Days
        itinerary = trip_data.get("itinerary", [])
        if itinerary:
            elements.append(Paragraph("Daily Itinerary", heading2_style))

            for day_item in itinerary:
                day_num = day_item.get("day", 1)
                day_date = day_item.get("date", "")
                theme = day_item.get("theme", "")

                day_header = f"Day {day_num}"
                if day_date:
                    day_header += f" ({day_date})"
                if theme:
                    day_header += f": {theme}"

                elements.append(Paragraph(day_header, day_title_style))

                activities = day_item.get("activities", [])
                if activities:
                    table_data = [["Time", "Activity", "Category", "Est. Cost"]]
                    for act in activities:
                        time_str = act.get("time", "")
                        title_str = act.get("title", "")
                        loc_str = act.get("location", "")
                        desc_str = act.get("description", "")
                        act_content = f"<b>{title_str}</b>"
                        if loc_str:
                            act_content += f"<br/><font color='#718096'>{loc_str}</font>"
                        if desc_str:
                            act_content += f"<br/>{desc_str}"

                        cat_str = act.get("category", "")
                        cost_str = f"{currency} {act.get('estimated_cost', 0)}"

                        table_data.append([
                            Paragraph(time_str, meta_style),
                            Paragraph(act_content, body_style),
                            Paragraph(cat_str, meta_style),
                            Paragraph(cost_str, meta_style)
                        ])

                    table = Table(table_data, colWidths=[65, 280, 90, 65])
                    table.setStyle(TableStyle([
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EDF2F7")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#2D3748")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("FONTSIZE", (0, 0), (-1, 0), 9),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ("TOPPADDING", (0, 0), (-1, -1), 6),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]))
                    elements.append(table)
                    elements.append(Spacer(1, 10))
                else:
                    elements.append(Paragraph("<i>No activities scheduled for this day.</i>", meta_style))
                    elements.append(Spacer(1, 6))

        # Tips Section
        tips = trip_data.get("tips", [])
        if tips:
            elements.append(Spacer(1, 10))
            elements.append(Paragraph("Travel Tips & Recommendations", heading2_style))
            for tip in tips:
                elements.append(Paragraph(f"&bull; {tip}", body_style))

        # Footer Notice
        elements.append(Spacer(1, 20))
        elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E2E8F0"), spaceAfter=8))
        elements.append(Paragraph(
            f"Generated by SmartJourney AI on {datetime.now().strftime('%B %d, %Y at %I:%M %p')} &bull; smartjourney.ai",
            meta_style
        ))

        doc.build(elements)
        buffer.seek(0)
        return buffer

    except Exception as e:
        logger.warning("ReportLab PDF generation encountered an error: %s. Generating plain PDF fallback.", e)
        # Fallback simple PDF writer
        buffer = io.BytesIO()
        text_content = (
            f"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            f"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            f"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
            f"xref\n0 4\n0000000000 65535 f\n0000000009 00000 n\n0000000056 00000 n\n0000000111 00000 n\n"
            f"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF\n"
        )
        buffer.write(text_content.encode("latin-1"))
        buffer.seek(0)
        return buffer


@trips_bp.route("/trips", methods=["GET"])
@require_auth
def list_trips():
    """
    List user's trips.
    Optional query parameter: status (upcoming, ongoing, completed).
    Filtered strictly by g.user_id.
    """
    try:
        user_id = g.user_id
        status_filter = request.args.get("status")
        db = get_db()

        trips = []
        if db is not None:
            query = db.collection("trips").where("user_id", "==", user_id)
            if status_filter:
                query = query.where("status", "==", status_filter.lower())

            for doc in query.stream():
                data = doc.to_dict()
                data["id"] = doc.id
                trips.append(data)

            # Sort by start_date descending
            trips.sort(key=lambda x: x.get("start_date") or x.get("startDate") or "", reverse=True)

        return success_response(
            data=trips,
            message="Trips retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error listing trips: %s", e)
        return error_response(f"Failed to list trips: {str(e)}", status=500)


@trips_bp.route("/trips", methods=["POST"])
@require_auth
def create_trip():
    """
    Create a new trip for the authenticated user.
    """
    try:
        user_id = g.user_id
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        destination = body.get("destination") or body.get("city")
        if not destination:
            return error_response("Destination is required.", status=400)

        title = body.get("title") or f"Trip to {destination}"
        start_date = body.get("start_date") or body.get("startDate") or ""
        end_date = body.get("end_date") or body.get("endDate") or ""
        status = body.get("status") or "upcoming"
        budget = float(body.get("budget") or 0.0)
        currency = body.get("currency") or "INR"
        itinerary = body.get("itinerary") or []
        travel_style = body.get("travel_style") or body.get("travelStyle") or "Balanced"
        notes = body.get("notes") or ""

        trip_doc = {
            "user_id": user_id,
            "title": title,
            "destination": destination,
            "origin": body.get("origin", ""),
            "travelers": body.get("travelers", 1),
            "start_date": start_date,
            "end_date": end_date,
            "status": status.lower(),
            "budget": budget,
            "currency": currency,
            "travel_style": travel_style,
            "itinerary": itinerary,
            "notes": notes,
            "total_estimated_cost": body.get("total_estimated_cost") or budget
        }
        trip_doc = add_timestamps(trip_doc, is_update=False)

        db = get_db()
        if db is not None:
            doc_ref = db.collection("trips").document()
            doc_ref.set(trip_doc)
            trip_doc["id"] = doc_ref.id
        else:
            return error_response("Database unavailable", status=503)

        return success_response(
            data=trip_doc,
            message="Trip created successfully",
            status=201
        )
    except Exception as e:
        logger.error("Error creating trip: %s", e)
        return error_response(f"Failed to create trip: {str(e)}", status=500)


@trips_bp.route("/trips/<trip_id>", methods=["GET"])
@require_auth
def get_trip(trip_id):
    """
    Get trip details with itinerary items. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("trips").document(trip_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Trip not found", status=404)

        trip_data = doc.to_dict()
        trip_data["id"] = doc.id

        # Verify ownership
        if trip_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this trip", status=403)

        return success_response(
            data=trip_data,
            message="Trip retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error getting trip %s: %s", trip_id, e)
        return error_response(f"Failed to retrieve trip: {str(e)}", status=500)


@trips_bp.route("/trips/<trip_id>", methods=["PUT"])
@require_auth
def update_trip(trip_id):
    """
    Update trip. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()
        body = request.get_json()

        if not body or not isinstance(body, dict):
            return error_response("Invalid request payload. Expected JSON object.", status=400)

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("trips").document(trip_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Trip not found", status=404)

        trip_data = doc.to_dict()

        # Verify ownership
        if trip_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this trip", status=403)

        # Fields allowed to update
        allowed_fields = [
            "title", "destination", "start_date", "startDate", "end_date", "endDate",
            "status", "budget", "currency", "travel_style", "travelStyle",
            "itinerary", "notes", "summary", "tips", "total_estimated_cost"
        ]

        updates = {}
        for key in allowed_fields:
            if key in body:
                if key == "startDate":
                    updates["start_date"] = body[key]
                elif key == "endDate":
                    updates["end_date"] = body[key]
                elif key == "travelStyle":
                    updates["travel_style"] = body[key]
                else:
                    updates[key] = body[key]

        updates = add_timestamps(updates, is_update=True)
        doc_ref.update(updates)

        trip_data.update(updates)
        trip_data["id"] = trip_id

        return success_response(
            data=trip_data,
            message="Trip updated successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error updating trip %s: %s", trip_id, e)
        return error_response(f"Failed to update trip: {str(e)}", status=500)


@trips_bp.route("/trips/<trip_id>", methods=["DELETE"])
@require_auth
def delete_trip(trip_id):
    """
    Delete trip. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("trips").document(trip_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Trip not found", status=404)

        trip_data = doc.to_dict()

        # Verify ownership
        if trip_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not own this trip", status=403)

        doc_ref.delete()

        return success_response(
            data={"trip_id": trip_id},
            message="Trip deleted successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error deleting trip %s: %s", trip_id, e)
        return error_response(f"Failed to delete trip: {str(e)}", status=500)


@trips_bp.route("/trips/<trip_id>/pdf", methods=["GET"])
@require_auth
def download_trip_pdf(trip_id):
    """
    Generate and return PDF for a trip. Verifies ownership.
    """
    try:
        user_id = g.user_id
        db = get_db()

        if db is None:
            return error_response("Database service unavailable", status=503)

        doc_ref = db.collection("trips").document(trip_id)
        doc = doc_ref.get()

        if not doc.exists:
            return error_response("Trip not found", status=404)

        trip_data = doc.to_dict()

        # Verify ownership
        if trip_data.get("user_id") != user_id:
            return error_response("Access forbidden: You do not have permission to download this trip", status=403)

        pdf_stream = _generate_trip_pdf(trip_data)

        filename = f"trip-{trip_id}.pdf"
        return send_file(
            pdf_stream,
            as_attachment=True,
            download_name=filename,
            mimetype="application/pdf"
        )
    except Exception as e:
        logger.error("Error generating trip PDF %s: %s", trip_id, e)
        return error_response(f"Failed to generate PDF: {str(e)}", status=500)
