import logging
from datetime import datetime, timedelta
import requests
from config import config

logger = logging.getLogger(__name__)

BASE_URL = "https://api.openweathermap.org/data/2.5"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WMO_WEATHER_MAP = {
    0: ("Clear sky", "01d"),
    1: ("Mainly clear", "01d"),
    2: ("Partly cloudy", "02d"),
    3: ("Overcast", "04d"),
    45: ("Foggy", "50d"),
    48: ("Depositing rime fog", "50d"),
    51: ("Light drizzle", "09d"),
    53: ("Moderate drizzle", "09d"),
    55: ("Dense drizzle", "09d"),
    61: ("Slight rain", "10d"),
    63: ("Moderate rain", "10d"),
    65: ("Heavy rain", "10d"),
    71: ("Slight snow", "13d"),
    73: ("Moderate snow", "13d"),
    75: ("Heavy snow", "13d"),
    80: ("Slight rain showers", "09d"),
    81: ("Moderate rain showers", "09d"),
    82: ("Violent rain showers", "09d"),
    95: ("Thunderstorm", "11d"),
    96: ("Thunderstorm with hail", "11d"),
    99: ("Severe thunderstorm", "11d"),
}


def _wmo_to_desc_icon(code: int) -> tuple:
    return WMO_WEATHER_MAP.get(int(code) if code is not None else 0, ("Clear sky", "01d"))


def _geocode_city_open_meteo(city: str):
    """Resolve city name to (lat, lng, resolved_name, country_code) using Open-Meteo geocoding."""
    clean_city = (city or "").split(",")[0].strip()
    if not clean_city:
        return None
    resp = requests.get(
        OPEN_METEO_GEOCODE_URL,
        params={"name": clean_city, "count": 1, "language": "en", "format": "json"},
        timeout=5,
    )
    if resp.status_code != 200:
        return None
    results = resp.json().get("results") or []
    if not results:
        return None
    top = results[0]
    return (
        top.get("latitude"),
        top.get("longitude"),
        top.get("name", clean_city),
        top.get("country_code", ""),
    )


def _fetch_open_meteo_weather(city: str, days: int = 5) -> dict:
    """Fetch real-time weather and daily forecast from Open-Meteo (free, no API key required)."""
    geo = _geocode_city_open_meteo(city)
    if not geo or geo[0] is None or geo[1] is None:
        return None

    lat, lng, resolved_name, country = geo
    forecast_days = min(max(int(days or 5), 1), 7)
    resp = requests.get(
        OPEN_METEO_FORECAST_URL,
        params={
            "latitude": lat,
            "longitude": lng,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,wind_speed_10m_max",
            "timezone": "auto",
            "forecast_days": forecast_days,
        },
        timeout=6,
    )
    if resp.status_code != 200:
        return None

    data = resp.json()
    current = data.get("current") or {}
    daily = data.get("daily") or {}

    cur_temp = round(float(current.get("temperature_2m", 0.0)), 1)
    cur_feels = round(float(current.get("apparent_temperature", cur_temp)), 1)
    cur_desc, cur_icon = _wmo_to_desc_icon(current.get("weather_code", 0))
    cur_humidity = int(current.get("relative_humidity_2m", 0) or 0)
    # Open-Meteo returns wind_speed_10m in km/h; convert to m/s to match OpenWeather metric units
    cur_wind_ms = round(float(current.get("wind_speed_10m", 0.0)) / 3.6, 1)

    dates = daily.get("time") or []
    codes = daily.get("weather_code") or []
    t_maxs = daily.get("temperature_2m_max") or []
    t_mins = daily.get("temperature_2m_min") or []
    humids = daily.get("relative_humidity_2m_mean") or []
    winds = daily.get("wind_speed_10m_max") or []

    forecast_list = []
    for idx, date_str in enumerate(dates[:forecast_days]):
        t_max = round(float(t_maxs[idx]), 1) if idx < len(t_maxs) and t_maxs[idx] is not None else cur_temp
        t_min = round(float(t_mins[idx]), 1) if idx < len(t_mins) and t_mins[idx] is not None else cur_temp
        avg_temp = round((t_max + t_min) / 2.0, 1)
        desc, icon = _wmo_to_desc_icon(codes[idx] if idx < len(codes) else 0)
        hum = int(round(float(humids[idx]))) if idx < len(humids) and humids[idx] is not None else cur_humidity
        w_ms = round(float(winds[idx]) / 3.6, 1) if idx < len(winds) and winds[idx] is not None else cur_wind_ms
        try:
            day_name = datetime.strptime(date_str, "%Y-%m-%d").strftime("%A")
        except ValueError:
            day_name = date_str

        forecast_list.append({
            "date": date_str,
            "day_name": day_name,
            "temp": avg_temp,
            "temp_min": t_min,
            "temp_max": t_max,
            "description": desc,
            "humidity": hum,
            "wind_speed": w_ms,
            "icon": icon,
            "icon_url": f"https://openweathermap.org/img/wn/{icon}@2x.png",
        })

    today_min = forecast_list[0]["temp_min"] if forecast_list else cur_temp
    today_max = forecast_list[0]["temp_max"] if forecast_list else cur_temp

    return {
        "city": resolved_name,
        "country": country,
        "temp": cur_temp,
        "temperature": cur_temp,
        "feels_like": cur_feels,
        "temp_min": today_min,
        "temp_max": today_max,
        "description": cur_desc,
        "humidity": cur_humidity,
        "wind_speed": cur_wind_ms,
        "icon": cur_icon,
        "icon_url": f"https://openweathermap.org/img/wn/{cur_icon}@2x.png",
        "days": len(forecast_list),
        "forecast": forecast_list,
        "provider": "open-meteo",
        "is_mock": False,
    }


def _generate_mock_weather(city: str) -> dict:
    """Generate fallback weather data only when all live weather providers fail."""
    return {
        "city": city.title(),
        "temp": 24.0,
        "temperature": 24.0,
        "feels_like": 24.5,
        "temp_min": 20.0,
        "temp_max": 27.0,
        "description": "Weather data temporarily unavailable",
        "humidity": 65,
        "wind_speed": 4.5,
        "icon": "03d",
        "icon_url": "https://openweathermap.org/img/wn/03d@2x.png",
        "is_mock": True,
        "warning": "Live weather providers are currently unreachable.",
    }


def _generate_mock_forecast(city: str, days: int = 5) -> dict:
    """Generate fallback forecast only when all live weather providers fail."""
    forecast_list = []
    base_date = datetime.now()
    conditions = [
        {"desc": "Sunny and clear", "icon": "01d", "temp": 26.0, "humidity": 50, "wind": 3.5},
        {"desc": "Partly cloudy", "icon": "02d", "temp": 24.5, "humidity": 58, "wind": 4.0},
        {"desc": "Scattered showers", "icon": "10d", "temp": 21.0, "humidity": 78, "wind": 5.5},
        {"desc": "Clear sky", "icon": "01d", "temp": 25.0, "humidity": 52, "wind": 3.8},
        {"desc": "Light breeze", "icon": "02d", "temp": 23.5, "humidity": 62, "wind": 4.2},
    ]

    for i in range(days):
        day_date = base_date + timedelta(days=i + 1)
        cond = conditions[i % len(conditions)]
        forecast_list.append({
            "date": day_date.strftime("%Y-%m-%d"),
            "day_name": day_date.strftime("%A"),
            "temp": cond["temp"],
            "temp_min": round(cond["temp"] - 3.5, 1),
            "temp_max": round(cond["temp"] + 3.0, 1),
            "description": cond["desc"],
            "humidity": cond["humidity"],
            "wind_speed": cond["wind"],
            "icon": cond["icon"],
            "icon_url": f"https://openweathermap.org/img/wn/{cond['icon']}@2x.png",
        })

    return {
        "city": city.title(),
        "days": days,
        "forecast": forecast_list,
        "is_mock": True,
        "warning": "Live weather forecast providers are currently unreachable.",
    }


def get_current_weather(city: str) -> dict:
    """
    Fetch current weather for a given city.
    Uses OpenWeatherMap when configured, otherwise Open-Meteo (free, no API key required).
    """
    api_key = config.OPENWEATHER_API_KEY
    if api_key:
        try:
            url = f"{BASE_URL}/weather"
            params = {"q": city, "appid": api_key, "units": "metric"}
            response = requests.get(url, params=params, timeout=5)

            if response.status_code == 200:
                data = response.json()
                weather_entry = data.get("weather", [{}])[0]
                main_data = data.get("main", {})
                wind_data = data.get("wind", {})
                icon_code = weather_entry.get("icon", "01d")
                temp_val = round(main_data.get("temp", 0), 1)

                return {
                    "city": data.get("name", city),
                    "country": data.get("sys", {}).get("country", ""),
                    "temp": temp_val,
                    "temperature": temp_val,
                    "feels_like": round(main_data.get("feels_like", 0), 1),
                    "temp_min": round(main_data.get("temp_min", 0), 1),
                    "temp_max": round(main_data.get("temp_max", 0), 1),
                    "description": weather_entry.get("description", "").capitalize(),
                    "humidity": main_data.get("humidity", 0),
                    "wind_speed": round(wind_data.get("speed", 0), 1),
                    "icon": icon_code,
                    "icon_url": f"https://openweathermap.org/img/wn/{icon_code}@2x.png",
                    "provider": "openweathermap",
                    "is_mock": False,
                }
            logger.warning("OpenWeatherMap returned status %d; falling back to Open-Meteo.", response.status_code)
        except Exception as e:
            logger.warning("OpenWeatherMap call failed for '%s': %s; falling back to Open-Meteo.", city, type(e).__name__)

    try:
        live_meteo = _fetch_open_meteo_weather(city, days=5)
        if live_meteo:
            return live_meteo
    except Exception as e:
        logger.warning("Open-Meteo weather call failed for '%s': %s", city, type(e).__name__)

    return _generate_mock_weather(city)


def get_forecast(city: str, days: int = 5) -> dict:
    """
    Fetch multi-day weather forecast for a given city.
    Uses OpenWeatherMap when configured, otherwise Open-Meteo (free, no API key required).
    """
    api_key = config.OPENWEATHER_API_KEY
    if api_key:
        try:
            url = f"{BASE_URL}/forecast"
            params = {"q": city, "appid": api_key, "units": "metric"}
            response = requests.get(url, params=params, timeout=5)

            if response.status_code == 200:
                data = response.json()
                raw_list = data.get("list", [])
                daily_aggregates = {}

                for item in raw_list:
                    dt_txt = item.get("dt_txt", "")
                    date_str = dt_txt.split(" ")[0] if " " in dt_txt else ""
                    if not date_str:
                        continue

                    if date_str not in daily_aggregates:
                        daily_aggregates[date_str] = {
                            "temps": [],
                            "descriptions": [],
                            "icons": [],
                            "humidity": [],
                            "wind_speeds": [],
                        }

                    main = item.get("main", {})
                    daily_aggregates[date_str]["temps"].append(main.get("temp", 0))
                    daily_aggregates[date_str]["humidity"].append(main.get("humidity", 0))
                    daily_aggregates[date_str]["wind_speeds"].append(item.get("wind", {}).get("speed", 0))

                    w = item.get("weather", [{}])[0]
                    if w.get("description"):
                        daily_aggregates[date_str]["descriptions"].append(w["description"])
                    if w.get("icon"):
                        daily_aggregates[date_str]["icons"].append(w["icon"])

                forecast_list = []
                for date_str, agg in list(daily_aggregates.items())[:days]:
                    temps = agg["temps"]
                    humids = agg["humidity"]
                    winds = agg["wind_speeds"]
                    date_obj = datetime.strptime(date_str, "%Y-%m-%d")

                    avg_temp = round(sum(temps) / len(temps), 1) if temps else 0
                    min_temp = round(min(temps), 1) if temps else 0
                    max_temp = round(max(temps), 1) if temps else 0
                    avg_humidity = round(sum(humids) / len(humids)) if humids else 0
                    avg_wind = round(sum(winds) / len(winds), 1) if winds else 0

                    desc = agg["descriptions"][len(agg["descriptions"]) // 2] if agg["descriptions"] else "Clear"
                    icon = agg["icons"][len(agg["icons"]) // 2] if agg["icons"] else "01d"

                    forecast_list.append({
                        "date": date_str,
                        "day_name": date_obj.strftime("%A"),
                        "temp": avg_temp,
                        "temp_min": min_temp,
                        "temp_max": max_temp,
                        "description": desc.capitalize(),
                        "humidity": avg_humidity,
                        "wind_speed": avg_wind,
                        "icon": icon,
                        "icon_url": f"https://openweathermap.org/img/wn/{icon}@2x.png",
                    })

                return {
                    "city": data.get("city", {}).get("name", city),
                    "country": data.get("city", {}).get("country", ""),
                    "days": len(forecast_list),
                    "forecast": forecast_list,
                    "provider": "openweathermap",
                    "is_mock": False,
                }
            logger.warning("OpenWeatherMap forecast returned %d; falling back to Open-Meteo.", response.status_code)
        except Exception as e:
            logger.warning("OpenWeatherMap forecast failed for '%s': %s; falling back to Open-Meteo.", city, type(e).__name__)

    try:
        live_meteo = _fetch_open_meteo_weather(city, days=days)
        if live_meteo and live_meteo.get("forecast"):
            return {
                "city": live_meteo["city"],
                "country": live_meteo.get("country", ""),
                "days": len(live_meteo["forecast"]),
                "forecast": live_meteo["forecast"],
                "provider": "open-meteo",
                "is_mock": False,
            }
    except Exception as e:
        logger.warning("Open-Meteo forecast failed for '%s': %s", city, type(e).__name__)

    return _generate_mock_forecast(city, days)
