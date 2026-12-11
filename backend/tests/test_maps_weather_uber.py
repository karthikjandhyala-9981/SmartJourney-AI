import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.services import maps_service, places_service, weather_service


class UberMapsWeatherTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()

    def _authed(self, method, path, **kwargs):
        headers = {"Authorization": "Bearer fake-token"}
        with patch("app.middleware.auth.is_firebase_initialized", return_value=True), \
             patch("firebase_admin.auth.verify_id_token", return_value={"uid": "u1", "email": "u1@example.com"}):
            return getattr(self.client, method)(path, headers=headers, **kwargs)

    def test_build_uber_ride_url_with_coordinates_and_my_location(self):
        url_coords = maps_service.build_uber_ride_url(
            pickup="Vijayawada Junction",
            dropoff="RK Beach",
            pickup_coords={"lat": 16.5186, "lng": 80.6198, "formatted_address": "Vijayawada Jn, AP", "nickname": "Vijayawada Jn"},
            dropoff_coords={"lat": 17.7143, "lng": 83.3236, "formatted_address": "RK Beach, Visakhapatnam", "nickname": "RK Beach"},
        )
        self.assertTrue(url_coords.startswith("https://m.uber.com/ul/?action=setPickup"))
        self.assertIn("pickup%5Blatitude%5D=16.518600", url_coords)
        self.assertIn("dropoff%5Blatitude%5D=17.714300", url_coords)
        self.assertIn("dropoff%5Bnickname%5D=RK+Beach", url_coords)

        url_gps = maps_service.build_uber_ride_url(
            pickup="my_location",
            dropoff="Airport",
            dropoff_coords={"lat": 17.7212, "lng": 83.2245, "formatted_address": "Visakhapatnam Airport", "nickname": "Airport"},
        )
        self.assertIn("pickup=my_location", url_gps)
        self.assertIn("dropoff%5Blongitude%5D=83.224500", url_gps)

    def test_uber_link_route_returns_uber_and_google_maps_urls(self):
        with patch("app.routes.maps.geocode_location") as mock_geo, \
             patch("app.routes.maps.get_route") as mock_route:
            mock_geo.side_effect = [
                {"lat": 17.72, "lng": 83.29, "formatted_address": "Visakhapatnam Railway Station", "nickname": "Railway Station"},
                {"lat": 17.71, "lng": 83.32, "formatted_address": "RK Beach, Visakhapatnam", "nickname": "RK Beach"},
            ]
            mock_route.return_value = {
                "distance_km": 4.2,
                "distance_text": "4.2 km",
                "duration_text": "12 mins",
                "origin_coords": {"lat": 17.72, "lng": 83.29, "formatted_address": "Visakhapatnam Railway Station", "nickname": "Railway Station"},
                "destination_coords": {"lat": 17.71, "lng": 83.32, "formatted_address": "RK Beach, Visakhapatnam", "nickname": "RK Beach"},
            }
            resp = self._authed(
                "post",
                "/api/maps/uber-link",
                json={"pickup": "Visakhapatnam Railway Station", "dropoff": "RK Beach"},
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertTrue(data["uber_url"].startswith("https://m.uber.com/ul/?action=setPickup"))
        self.assertTrue(data["google_maps_url"].startswith("https://www.google.com/maps/dir/"))
        self.assertEqual(data["distance_text"], "4.2 km")

    def test_places_search_uses_osm_when_google_key_absent(self):
        fake_osm_resp = SimpleNamespace(
            status_code=200,
            json=lambda: [
                {
                    "osm_id": 101,
                    "name": "Novotel Visakhapatnam",
                    "display_name": "Novotel Visakhapatnam, Beach Road, Visakhapatnam",
                    "lat": "17.7105",
                    "lon": "83.3168",
                    "type": "hotel",
                }
            ],
        )
        with patch.object(places_service.config, "GOOGLE_MAPS_API_KEY", ""), \
             patch.object(places_service.requests, "get", return_value=fake_osm_resp):
            res = places_service.search_places("hotels in Visakhapatnam")

        self.assertEqual(res["provider"], "openstreetmap")
        self.assertEqual(res["total"], 1)
        self.assertEqual(res["results"][0]["name"], "Novotel Visakhapatnam")
        self.assertIn("m.uber.com/ul/", res["results"][0]["uber_url"])

    def test_weather_uses_open_meteo_when_openweather_key_absent(self):
        fake_geo_resp = SimpleNamespace(
            status_code=200,
            json=lambda: {
                "results": [{"latitude": 17.6868, "longitude": 83.2185, "name": "Visakhapatnam", "country_code": "IN"}]
            },
        )
        fake_meteo_resp = SimpleNamespace(
            status_code=200,
            json=lambda: {
                "current": {
                    "temperature_2m": 29.4,
                    "apparent_temperature": 31.2,
                    "relative_humidity_2m": 68,
                    "weather_code": 2,
                    "wind_speed_10m": 14.4,
                },
                "daily": {
                    "time": ["2026-12-01", "2026-12-02"],
                    "weather_code": [2, 0],
                    "temperature_2m_max": [31.0, 30.5],
                    "temperature_2m_min": [24.0, 23.5],
                    "relative_humidity_2m_mean": [65, 60],
                    "wind_speed_10m_max": [18.0, 14.4],
                },
            },
        )
        with patch.object(weather_service.config, "OPENWEATHER_API_KEY", ""), \
             patch.object(weather_service.requests, "get", side_effect=[fake_geo_resp, fake_meteo_resp]):
            w = weather_service.get_current_weather("Visakhapatnam")

        self.assertFalse(w["is_mock"])
        self.assertEqual(w["provider"], "open-meteo")
        self.assertEqual(w["city"], "Visakhapatnam")
        self.assertEqual(w["temperature"], 29.4)
        self.assertEqual(w["temp"], 29.4)
        self.assertEqual(w["description"], "Partly cloudy")
        self.assertEqual(len(w["forecast"]), 2)

    def test_build_redbus_search_url_and_route(self):
        url = maps_service.build_redbus_search_url(
            origin="Vijayawada, AP",
            destination="Visakhapatnam",
            journey_date="2026-12-20",
            bus_preference="AC Sleeper",
        )
        self.assertTrue(url.startswith("https://www.redbus.in/bus-tickets/vijayawada-to-visakhapatnam?"))
        self.assertIn("fromCityName=Vijayawada", url)
        self.assertIn("toCityName=Visakhapatnam", url)
        self.assertIn("onward=20-Dec-2026", url)
        self.assertIn("busType=A%2FC", url)

        with patch("app.routes.maps.get_route") as mock_route:
            mock_route.return_value = {
                "distance_km": 348.0,
                "distance_text": "348 km",
                "duration_text": "6 hrs 30 mins",
                "origin_coords": {"lat": 16.5062, "lng": 80.6480},
                "destination_coords": {"lat": 17.6868, "lng": 83.2185},
            }
            resp = self._authed(
                "post",
                "/api/maps/redbus-link",
                json={
                    "origin": "Vijayawada",
                    "destination": "Visakhapatnam",
                    "journey_date": "2026-12-20",
                    "bus_preference": "Non-AC Seater",
                    "passengers": 2,
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()["data"]
        self.assertIn("onward=20-Dec-2026", data["redbus_url"])
        self.assertIn("busType=Non-A%2FC", data["redbus_url"])
        self.assertEqual(data["apsrtc_url"], "https://www.apsrtconline.in/")
        self.assertEqual(data["distance_text"], "348 km")


if __name__ == "__main__":
    unittest.main()
