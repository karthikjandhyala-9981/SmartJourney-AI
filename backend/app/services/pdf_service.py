import io
import logging
from datetime import datetime
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    HRFlowable,
    KeepTogether
)

logger = logging.getLogger(__name__)


def generate_itinerary_pdf(trip_data: dict, user_data: dict = None) -> bytes:
    """
    Generate a professional ReportLab PDF for a travel itinerary.
    Includes:
    - SmartJourney AI header and branding
    - Trip details (destination, dates, travelers, budget)
    - Day-wise itinerary with attractions, timings, activities
    - Hotel and restaurant suggestions
    - Budget breakdown
    - Weather info if present
    - Google Maps links
    Returns PDF bytes.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    # Brand Colors
    PRIMARY = colors.HexColor("#2563EB")     # Royal Blue
    SECONDARY = colors.HexColor("#1E293B")   # Slate Dark
    ACCENT = colors.HexColor("#0D9488")      # Teal
    LIGHT_BG = colors.HexColor("#F8FAFC")    # Cool White/Gray
    BORDER_COLOR = colors.HexColor("#E2E8F0")

    # Custom Styles
    brand_title_style = ParagraphStyle(
        "BrandTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=24,
        leading=28,
        textColor=PRIMARY
    )
    brand_sub_style = ParagraphStyle(
        "BrandSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#64748B")
    )
    h1_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=SECONDARY,
        spaceBefore=14,
        spaceAfter=6
    )
    h2_style = ParagraphStyle(
        "DayHeading",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15,
        textColor=PRIMARY,
        spaceBefore=8,
        spaceAfter=4
    )
    body_style = ParagraphStyle(
        "BodyDark",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=SECONDARY
    )
    body_bold = ParagraphStyle(
        "BodyDarkBold",
        parent=body_style,
        fontName="Helvetica-Bold"
    )
    table_cell = ParagraphStyle(
        "TableCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=SECONDARY
    )
    table_header = ParagraphStyle(
        "TableHeader",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.white
    )
    link_style = ParagraphStyle(
        "MapLink",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.5,
        leading=11,
        textColor=PRIMARY
    )

    story = []

    # 1. Header & Branding
    story.append(Paragraph("SmartJourney AI", brand_title_style))
    story.append(Paragraph("Intelligent, Explainable Spatio-Temporal Travel Itinerary", brand_sub_style))
    story.append(Spacer(1, 8))
    story.append(HRFlowable(width="100%", thickness=2, color=PRIMARY, spaceBefore=2, spaceAfter=14))

    # 2. Trip Overview Card / Table
    destination = trip_data.get("destination", "Explore Destination")
    start_date = trip_data.get("start_date", "TBD")
    end_date = trip_data.get("end_date", "TBD")
    duration_days = trip_data.get("duration_days") or trip_data.get("num_days", len(trip_data.get("days", [])))
    travelers = trip_data.get("travelers", 1)
    total_budget = trip_data.get("budget", "Flexible")
    user_name = user_data.get("name", "Traveler") if user_data else "SmartJourney Traveler"

    overview_data = [
        [
            Paragraph(f"<b>Destination:</b> {destination}", body_style),
            Paragraph(f"<b>Duration:</b> {duration_days} Day(s)", body_style)
        ],
        [
            Paragraph(f"<b>Dates:</b> {start_date} to {end_date}", body_style),
            Paragraph(f"<b>Travelers:</b> {travelers}", body_style)
        ],
        [
            Paragraph(f"<b>Prepared For:</b> {user_name}", body_style),
            Paragraph(f"<b>Budget:</b> INR {total_budget:,.2f}" if isinstance(total_budget, (int, float)) else f"<b>Budget:</b> {total_budget}", body_style)
        ],
        [
            Paragraph(f"<b>Generated On:</b> {datetime.now().strftime('%B %d, %Y')}", body_style),
            Paragraph("<b>Planning Mode:</b> AI Spatio-Temporal Optimized", body_style)
        ]
    ]

    overview_table = Table(overview_data, colWidths=[260, 270])
    overview_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 1, BORDER_COLOR),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(overview_table)
    story.append(Spacer(1, 14))

    # 3. Weather Forecast (if available)
    weather_info = trip_data.get("weather") or trip_data.get("weather_forecast", {})
    forecast_list = weather_info.get("forecast", [])
    if forecast_list:
        story.append(Paragraph("Weather Outlook", h1_style))
        weather_table_data = [
            [
                Paragraph("Date", table_header),
                Paragraph("Forecast", table_header),
                Paragraph("Avg Temp", table_header),
                Paragraph("Min / Max", table_header),
                Paragraph("Humidity", table_header)
            ]
        ]
        for w in forecast_list[:5]:
            weather_table_data.append([
                Paragraph(w.get("date", ""), table_cell),
                Paragraph(w.get("description", "Pleasant"), table_cell),
                Paragraph(f"{w.get('temp', '--')} °C", table_cell),
                Paragraph(f"{w.get('temp_min', '--')}° / {w.get('temp_max', '--')}°", table_cell),
                Paragraph(f"{w.get('humidity', '--')}%", table_cell)
            ])

        weather_table = Table(weather_table_data, colWidths=[90, 160, 90, 100, 90])
        weather_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(weather_table)
        story.append(Spacer(1, 14))

    # 4. Day-Wise Schedule
    days = trip_data.get("days", [])
    if days:
        story.append(Paragraph("Daily Itinerary & POI Recommendations", h1_style))

        for day in days:
            day_num = day.get("day", 1)
            day_theme = day.get("theme", f"Day {day_num} Highlights")
            day_elements = []

            day_elements.append(Paragraph(f"Day {day_num}: {day_theme}", h2_style))

            activities = day.get("activities", [])
            if activities:
                act_rows = [
                    [
                        Paragraph("Time", table_header),
                        Paragraph("Attraction / Activity", table_header),
                        Paragraph("Details & Explanation", table_header),
                        Paragraph("Map Link", table_header)
                    ]
                ]
                for act in activities:
                    time_slot = act.get("time", "--:--")
                    poi_name = act.get("name") or act.get("title", "Attraction")
                    explanation = act.get("explanation") or act.get("description", "Recommended spot")
                    maps_query = act.get("maps_url") or f"https://www.google.com/maps/search/?api=1&query={poi_name.replace(' ', '+')}+{destination.replace(' ', '+')}"
                    map_link = f"<a href='{maps_query}' color='#2563EB'><u>View Map</u></a>"

                    act_rows.append([
                        Paragraph(time_slot, table_cell),
                        Paragraph(f"<b>{poi_name}</b>", table_cell),
                        Paragraph(explanation, table_cell),
                        Paragraph(map_link, link_style)
                    ])

                act_table = Table(act_rows, colWidths=[65, 140, 245, 80])
                act_table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                    ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                    ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]))
                day_elements.append(act_table)
            else:
                day_elements.append(Paragraph("Free exploration and relaxation time.", body_style))

            day_elements.append(Spacer(1, 10))
            story.append(KeepTogether(day_elements))

    # 5. Lodging and Dining Recommendations
    hotels = trip_data.get("hotels", [])
    restaurants = trip_data.get("restaurants", [])
    if hotels or restaurants:
        story.append(Spacer(1, 10))
        story.append(Paragraph("Hotels & Dining Suggestions", h1_style))

        if hotels:
            story.append(Paragraph("Recommended Accommodations", body_bold))
            hotel_data = [[Paragraph("Hotel Name", table_header), Paragraph("Rating", table_header), Paragraph("Address / Neighborhood", table_header)]]
            for h in hotels[:4]:
                name = h.get("name", "Hotel")
                rating = f"{h.get('rating', '4.5')} ★"
                addr = h.get("address") or h.get("vicinity", "Central location")
                hotel_data.append([
                    Paragraph(f"<b>{name}</b>", table_cell),
                    Paragraph(rating, table_cell),
                    Paragraph(addr, table_cell)
                ])
            h_table = Table(hotel_data, colWidths=[180, 70, 280])
            h_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(h_table)
            story.append(Spacer(1, 8))

        if restaurants:
            story.append(Paragraph("Recommended Culinary Spots", body_bold))
            rest_data = [[Paragraph("Restaurant", table_header), Paragraph("Cuisine / Rating", table_header), Paragraph("Address", table_header)]]
            for r in restaurants[:4]:
                name = r.get("name", "Restaurant")
                rating = f"{r.get('rating', '4.4')} ★"
                addr = r.get("address") or r.get("vicinity", "Near attractions")
                rest_data.append([
                    Paragraph(f"<b>{name}</b>", table_cell),
                    Paragraph(rating, table_cell),
                    Paragraph(addr, table_cell)
                ])
            r_table = Table(rest_data, colWidths=[180, 100, 250])
            r_table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(r_table)
            story.append(Spacer(1, 10))

    # 6. Budget Overview Breakdown
    budget_breakdown = trip_data.get("budget_breakdown")
    if budget_breakdown and isinstance(budget_breakdown, dict):
        story.append(Paragraph("Budget Overview & Allocation", h1_style))
        b_rows = [[Paragraph("Category", table_header), Paragraph("Estimated Amount", table_header), Paragraph("Share (%)", table_header)]]
        tot = sum(v for v in budget_breakdown.values() if isinstance(v, (int, float))) or 1.0

        for cat, val in budget_breakdown.items():
            if isinstance(val, (int, float)):
                share = round((val / tot) * 100, 1)
                b_rows.append([
                    Paragraph(cat.capitalize(), table_cell),
                    Paragraph(f"INR {val:,.2f}", table_cell),
                    Paragraph(f"{share}%", table_cell)
                ])

        b_rows.append([
            Paragraph("<b>Total Estimated Budget</b>", table_cell),
            Paragraph(f"<b>INR {tot:,.2f}</b>", table_cell),
            Paragraph("<b>100%</b>", table_cell)
        ])

        b_table = Table(b_rows, colWidths=[200, 170, 160])
        b_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, LIGHT_BG]),
            ("BACKGROUND", (0, -1), (-1, -1), LIGHT_BG),
            ("BOX", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER_COLOR),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(b_table)
        story.append(Spacer(1, 14))

    # Footer note
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER_COLOR, spaceBefore=10, spaceAfter=8))
    footer_text = (
        "<i>Generated by SmartJourney AI with Spatio-Temporal Graph Neural Network (ST-GSN) optimization. "
        "Real-time hours, weather, and rates may vary during travel.</i>"
    )
    story.append(Paragraph(footer_text, ParagraphStyle("Footer", parent=styles["Normal"], fontSize=8, leading=10, textColor=colors.gray)))

    # Build PDF
    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def generate_booking_pdf(booking_data: dict, trip_data: dict = None) -> io.BytesIO:
    """
    Generate an in-memory ReportLab PDF summary for a single reservation record.
    Returns a seeked io.BytesIO buffer compatible with Flask send_file.
    """
    from xml.sax.saxutils import escape

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40,
        leftMargin=40,
        topMargin=40,
        bottomMargin=40,
    )
    styles = getSampleStyleSheet()

    primary = colors.HexColor("#5145CD")
    dark = colors.HexColor("#1E293B")
    muted = colors.HexColor("#64748B")
    light_bg = colors.HexColor("#F8FAFC")
    border = colors.HexColor("#E2E8F0")

    title_style = ParagraphStyle(
        "BookingPdfTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=primary,
    )
    sub_style = ParagraphStyle(
        "BookingPdfSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=muted,
    )
    section_style = ParagraphStyle(
        "BookingPdfSection",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=16,
        textColor=dark,
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "BookingPdfCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=dark,
    )

    story = [
        Paragraph("SmartJourney AI — Reservation Summary", title_style),
        Paragraph("Personal reservation record and travel expense summary", sub_style),
        Spacer(1, 8),
        HRFlowable(width="100%", thickness=1.5, color=primary, spaceBefore=2, spaceAfter=14),
    ]

    b_type = str(booking_data.get("booking_type") or booking_data.get("type") or "reservation").replace("_", " ").title()
    status = str(booking_data.get("status") or "planned").replace("_", " ").title()
    source = str(booking_data.get("confirmation_source") or "user_recorded").replace("_", " ").title()
    currency = escape(str(booking_data.get("currency") or "INR"))
    amount = float(booking_data.get("amount") or 0.0)
    non_ref = float(booking_data.get("non_refundable_cost") or 0.0)

    route_text = " -> ".join(
        part for part in [str(booking_data.get("origin") or "").strip(), str(booking_data.get("destination") or "").strip()] if part
    ) or "Not specified"

    rows = [
        ["Title", escape(str(booking_data.get("title") or "Reservation"))],
        ["Category", escape(b_type)],
        ["Provider", escape(str(booking_data.get("provider_name") or booking_data.get("provider") or "Not specified"))],
        ["Booking Reference / PNR", escape(str(booking_data.get("booking_reference") or booking_data.get("reference") or "Not recorded"))],
        ["Route / Location", escape(route_text)],
        ["Start / Check-in Date", escape(str(booking_data.get("start_date") or booking_data.get("date") or "TBD"))],
        ["End / Check-out Date", escape(str(booking_data.get("end_date") or "N/A"))],
        ["Passengers / Guests", escape(str(booking_data.get("passenger_count") or 1))],
        ["Amount", f"{currency} {amount:,.2f}"],
        ["Status", escape(status)],
        ["Confirmation Source", escape(source)],
    ]
    if status.lower() == "cancelled" and non_ref > 0:
        rows.append(["Non-Refundable Cost", f"{currency} {non_ref:,.2f}"])
    if trip_data:
        trip_label = f"{trip_data.get('title') or trip_data.get('destination', 'Trip')} ({trip_data.get('start_date', '')} - {trip_data.get('end_date', '')})"
        rows.append(["Associated Trip", escape(trip_label)])
    if booking_data.get("external_url"):
        rows.append(["Provider Link", escape(str(booking_data.get("external_url")))])

    table_data = [
        [Paragraph(f"<b>{escape(k)}</b>", cell_style), Paragraph(v, cell_style)]
        for k, v in rows
    ]
    summary_table = Table(table_data, colWidths=[165, 365])
    summary_table.setStyle(TableStyle([
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, light_bg]),
        ("BOX", (0, 0), (-1, -1), 0.5, border),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, border),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(summary_table)

    details = booking_data.get("details")
    if isinstance(details, dict) and details:
        detail_rows = [
            [
                Paragraph(f"<b>{escape(str(k).replace('_', ' ').title())}</b>", cell_style),
                Paragraph(escape(str(v)), cell_style),
            ]
            for k, v in details.items()
            if v not in (None, "", [])
        ]
        if detail_rows:
            story.append(Paragraph("Category Details", section_style))
            d_table = Table(detail_rows, colWidths=[165, 365])
            d_table.setStyle(TableStyle([
                ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, light_bg]),
                ("BOX", (0, 0), (-1, -1), 0.5, border),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, border),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(d_table)

    if booking_data.get("notes"):
        story.append(Paragraph("Notes", section_style))
        story.append(Paragraph(escape(str(booking_data["notes"])), cell_style))

    story.append(Spacer(1, 18))
    story.append(HRFlowable(width="100%", thickness=0.5, color=border, spaceAfter=8))
    story.append(Paragraph(
        f"<i>Generated on {datetime.now().strftime('%B %d, %Y at %I:%M %p')}. "
        "This document is a user-recorded summary in SmartJourney AI; verify final schedules, cancellations, "
        "and refunds directly with the official provider.</i>",
        ParagraphStyle("BookingPdfFooter", parent=styles["Normal"], fontSize=8, leading=11, textColor=muted),
    ))

    doc.build(story)
    buffer.seek(0)
    return buffer
