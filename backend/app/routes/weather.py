import logging
from flask import Blueprint, request, g
from app.middleware.auth import require_auth
from app.utils.response import success_response, error_response
from app.services.weather_service import get_current_weather, get_forecast

logger = logging.getLogger(__name__)

weather_bp = Blueprint("weather", __name__, url_prefix="/api")


@weather_bp.route("/weather", methods=["GET"])
@require_auth
def get_weather():
    """
    Get weather for a city.
    Query parameters:
    - city: name of city (required)
    - days: number of forecast days (optional, default 5)
    - include_forecast: boolean flag whether to include 5-day forecast (default true)
    """
    try:
        city = request.args.get("city")
        if not city or not str(city).strip():
            return error_response("Query parameter 'city' is required.", status=400)

        city = city.strip()
        include_forecast = request.args.get("include_forecast", "true").lower() in ("true", "1", "yes")
        days = int(request.args.get("days", 5))

        current_weather = get_current_weather(city)
        response_data = dict(current_weather)

        if include_forecast:
            forecast_data = get_forecast(city, days=days)
            response_data["forecast"] = forecast_data.get("forecast", [])

        return success_response(
            data=response_data,
            message=f"Weather for {city.title()} retrieved successfully",
            status=200
        )
    except Exception as e:
        logger.error("Error retrieving weather: %s", e)
        return error_response(f"Failed to retrieve weather: {str(e)}", status=500)
