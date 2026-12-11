import json
import logging
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import create_app
from app.routes.trips import _generate_trip_pdf
from app.services import planner_service
from app.services.planner_service import (
    ITINERARY_JSON_SCHEMA,
    ItineraryValidationError,
    PlannerConfigError,
    PlannerInputError,
    PlannerRateLimitError,
    generate_itinerary,
    parse_itinerary_json,
    validate_itinerary_payload,
)


def _sample_itinerary_dict(num_days: int = 2, currency: str = "INR", start_day: int = 1) -> dict:
    days = []
    for offset in range(num_days):
        d = start_day + offset
        days.append({
            "day": d,
            "date": f"2026-12-{10 + d - 1:02d}",
            "theme": f"Day {d} Highlights",
            "estimated_daily_cost": 3500,
            "activities": [
                {
                    "id": f"act_{d}_1",
                    "time": "09:00 AM",
                    "title": f"Morning Landmark {d}",
                    "category": "Sightseeing",
                    "location": "RK Beach, Visakhapatnam",
                    "description": "Morning walk along the coastline and local sights.",
                    "duration": "2 hours",
                    "estimated_cost": 1500,
                    "notes": "Arrive early for sunrise.",
                },
                {
                    "id": f"act_{d}_2",
                    "time": "01:00 PM",
                    "title": f"Local Lunch {d}",
                    "category": "Food & Dining",
                    "location": "MVP Colony, Visakhapatnam",
                    "description": "Traditional Andhra meal with family.",
                    "duration": "1.5 hours",
                    "estimated_cost": 2000,
                    "notes": "Try local seafood.",
                },
            ],
        })

    return {
        "title": f"{num_days}-Day Family Trip to Visakhapatnam",
        "destination": "Visakhapatnam",
        "summary": "A coastal family getaway with cultural sights and local food.",
        "currency": currency,
        "total_estimated_cost": 3500 * num_days,
        "days": days,
        "tips": ["Carry sunscreen", "Book train tickets in advance"],
    }


def _mock_completion(
    content: str,
    finish_reason: str = "stop",
    completion_tokens: int = 900,
    reasoning_tokens: int = 200,
):
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason=finish_reason,
                message=SimpleNamespace(content=content),
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=400,
            completion_tokens=completion_tokens,
            total_tokens=400 + completion_tokens,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning_tokens),
        ),
    )


class _FakeBadRequestError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class _FakeRateLimitError(Exception):
    def __init__(self, message: str = "Rate limit exceeded", status_code: int = 429):
        super().__init__(message)
        self.status_code = status_code


class PlannerParserAndValidationTests(unittest.TestCase):
    def test_parse_valid_raw_json(self):
        payload = _sample_itinerary_dict(2)
        parsed = parse_itinerary_json(json.dumps(payload), finish_reason="stop")
        self.assertEqual(parsed["destination"], "Visakhapatnam")
        self.assertEqual(len(parsed["days"]), 2)

    def test_parse_markdown_json_code_fence(self):
        payload = _sample_itinerary_dict(2)
        fenced = f"```json\n{json.dumps(payload, indent=2)}\n```"
        parsed = parse_itinerary_json(fenced, finish_reason="stop")
        self.assertEqual(parsed["title"], payload["title"])

    def test_parse_plain_code_fence_with_surrounding_text(self):
        payload = _sample_itinerary_dict(2)
        wrapped = f"Here is your itinerary:\n```\n{json.dumps(payload)}\n```\nEnjoy!"
        parsed = parse_itinerary_json(wrapped, finish_reason="stop")
        self.assertEqual(parsed["summary"], payload["summary"])

    def test_parse_empty_responses(self):
        for empty_val in (None, "", "   \n\t  ", "```json\n\n```"):
            with self.assertRaises(ItineraryValidationError) as ctx:
                parse_itinerary_json(empty_val, finish_reason="stop")
            self.assertEqual(ctx.exception.category, "empty_response")

    def test_parse_truncated_json_detected(self):
        truncated = '{"title": "Trip", "days": [{"day": 1, "activities": ['
        with self.assertRaises(ItineraryValidationError) as ctx:
            parse_itinerary_json(truncated, finish_reason="length")
        self.assertEqual(ctx.exception.category, "truncated_response")

        # Also detect truncated JSON even if finish_reason wasn't provided
        with self.assertRaises(ItineraryValidationError) as ctx2:
            parse_itinerary_json(truncated, finish_reason="stop")
        self.assertEqual(ctx2.exception.category, "truncated_response")

    def test_parse_invalid_json_and_non_object(self):
        with self.assertRaises(ItineraryValidationError) as ctx:
            parse_itinerary_json("{not valid json}", finish_reason="stop")
        self.assertEqual(ctx.exception.category, "invalid_json")

        with self.assertRaises(ItineraryValidationError) as ctx2:
            parse_itinerary_json("[1, 2, 3]", finish_reason="stop")
        self.assertEqual(ctx2.exception.category, "invalid_json")

    def test_validate_valid_itinerary_aligns_dates_and_currency(self):
        payload = _sample_itinerary_dict(3, currency="INR")
        validated = validate_itinerary_payload(
            payload,
            expected_days=3,
            destination="Visakhapatnam",
            currency="INR",
            start_dt=datetime(2026, 12, 10),
        )
        self.assertEqual(validated["destination"], "Visakhapatnam")
        self.assertEqual(validated["currency"], "INR")
        self.assertEqual(validated["source"], "llm_unverified")
        self.assertEqual([d["date"] for d in validated["days"]], ["2026-12-10", "2026-12-11", "2026-12-12"])

    def test_validate_rejects_mismatched_day_count(self):
        payload = _sample_itinerary_dict(2)
        with self.assertRaises(ItineraryValidationError) as ctx:
            validate_itinerary_payload(
                payload,
                expected_days=3,
                destination="Visakhapatnam",
                currency="INR",
            )
        self.assertIn("Expected 3 day(s) starting at day 1, got 2", ctx.exception.detail)

    def test_validate_rejects_incomplete_fields_and_invalid_expenses(self):
        # Missing title
        bad_title = _sample_itinerary_dict(1)
        bad_title["title"] = "   "
        with self.assertRaises(ItineraryValidationError):
            validate_itinerary_payload(bad_title, 1, "Visakhapatnam", "INR")

        # Empty activities
        no_acts = _sample_itinerary_dict(1)
        no_acts["days"][0]["activities"] = []
        with self.assertRaises(ItineraryValidationError):
            validate_itinerary_payload(no_acts, 1, "Visakhapatnam", "INR")

        # Negative activity cost
        neg_cost = _sample_itinerary_dict(1)
        neg_cost["days"][0]["activities"][0]["estimated_cost"] = -100
        with self.assertRaises(ItineraryValidationError):
            validate_itinerary_payload(neg_cost, 1, "Visakhapatnam", "INR")

        # Non-numeric daily cost
        bad_daily = _sample_itinerary_dict(1)
        bad_daily["days"][0]["estimated_daily_cost"] = "free"
        with self.assertRaises(ItineraryValidationError):
            validate_itinerary_payload(bad_daily, 1, "Visakhapatnam", "INR")

        # Boolean total cost
        bool_total = _sample_itinerary_dict(1)
        bool_total["total_estimated_cost"] = True
        with self.assertRaises(ItineraryValidationError):
            validate_itinerary_payload(bool_total, 1, "Visakhapatnam", "INR")


class PlannerGenerationAndRetryTests(unittest.TestCase):
    def _base_params(self):
        return {
            "origin": "Vijayawada",
            "destination": "Visakhapatnam",
            "start_date": "2026-12-10",
            "end_date": "2026-12-11",
            "travelers": 2,
            "budget": 15000,
            "transport": "Train",
            "travel_style": "Family",
            "interests": ["Culture", "Food"],
            "currency": "INR",
        }

    def test_retries_once_on_json_validate_failed_400_and_succeeds(self):
        calls = []
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class FakeClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            raise _FakeBadRequestError(
                                "Error code: 400 - {'error': {'message': 'Failed to validate JSON. Please adjust your prompt.', 'code': 'json_validate_failed'}}"
                            )
                        return _mock_completion(valid_json)

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-secret-key-should-not-log"), \
             patch.object(planner_service, "_create_openai_client", return_value=FakeClient()):
            result = generate_itinerary(self._base_params(), user_id="secret-user-123")

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["response_format"]["type"], "json_schema")
        self.assertEqual(calls[0]["response_format"]["json_schema"]["schema"], ITINERARY_JSON_SCHEMA)
        self.assertNotIn("response_format", calls[1])
        self.assertEqual(len(result["days"]), 2)
        self.assertEqual(result["currency"], "INR")

    def test_retries_once_on_malformed_http_200_and_raises_without_fabricating(self):
        calls = []

        class AlwaysMalformedClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        return _mock_completion('{"title": "Incomplete"}')

        with patch.object(planner_service.config, "OPENAI_API_KEY", "super-secret-api-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=AlwaysMalformedClient()), \
             self.assertLogs(planner_service.logger, level="WARNING") as log_ctx:
            with self.assertRaises(ItineraryValidationError) as ctx:
                generate_itinerary(self._base_params(), user_id="private-user-uid")

        self.assertEqual(len(calls), 2)
        self.assertEqual(ctx.exception.status_code, 502)
        combined_logs = "\n".join(log_ctx.output)
        self.assertNotIn("super-secret-api-key", combined_logs)
        self.assertNotIn("private-user-uid", combined_logs)

    def test_rate_limit_429_does_not_retry(self):
        calls = []

        class RateLimitedClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        raise _FakeRateLimitError()

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=RateLimitedClient()):
            with self.assertRaises(PlannerRateLimitError) as ctx:
                generate_itinerary(self._base_params())

        self.assertEqual(len(calls), 1)
        self.assertEqual(ctx.exception.status_code, 429)

    def test_missing_api_key_raises_config_error(self):
        with patch.object(planner_service.config, "OPENAI_API_KEY", ""):
            with self.assertRaises(PlannerConfigError) as ctx:
                generate_itinerary(self._base_params())
        self.assertEqual(ctx.exception.status_code, 503)

    def test_invalid_travel_dates_raise_input_error(self):
        params = self._base_params()
        params["start_date"] = "2026-12-15"
        params["end_date"] = "2026-12-10"
        with self.assertRaises(PlannerInputError) as ctx:
            generate_itinerary(params)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_pdf_compatibility_with_generated_itinerary(self):
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class ValidClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        return _mock_completion(f"```json\n{valid_json}\n```")

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=ValidClient()):
            plan = generate_itinerary(self._base_params())

        trip_doc = {
            "title": plan["title"],
            "destination": plan["destination"],
            "start_date": "2026-12-10",
            "end_date": "2026-12-11",
            "status": "upcoming",
            "budget": 15000,
            "currency": plan["currency"],
            "summary": plan["summary"],
            "itinerary": plan["days"],
            "tips": plan["tips"],
        }
        pdf_buf = _generate_trip_pdf(trip_doc)
        pdf_bytes = pdf_buf.read()
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))


class PlannerRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.client = self.app.test_client()
        self.auth_headers = {"Authorization": "Bearer fake-firebase-token"}

    def _post_generate(self, payload):
        with patch("app.middleware.auth.is_firebase_initialized", return_value=True), \
             patch("firebase_admin.auth.verify_id_token", return_value={"uid": "user-1", "email": "user@example.com"}):
            return self.client.post("/api/planner/generate", json=payload, headers=self.auth_headers)

    def test_route_returns_200_for_valid_ai_response(self):
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class ValidClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        return _mock_completion(valid_json)

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=ValidClient()):
            resp = self._post_generate({
                "origin": "Vijayawada",
                "destination": "Visakhapatnam",
                "start_date": "2026-12-10",
                "end_date": "2026-12-11",
                "travelers": 2,
                "budget": 15000,
                "currency": "INR",
            })

        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["success"])
        self.assertEqual(len(body["data"]["days"]), 2)

    def test_route_returns_400_for_invalid_dates(self):
        resp = self._post_generate({
            "destination": "Visakhapatnam",
            "start_date": "2026-12-20",
            "end_date": "2026-12-10",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertFalse(resp.get_json()["success"])

    def test_route_returns_502_not_500_for_invalid_ai_output(self):
        class BadClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        return _mock_completion("")

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=BadClient()):
            resp = self._post_generate({
                "destination": "Visakhapatnam",
                "start_date": "2026-12-10",
                "end_date": "2026-12-11",
            })

        self.assertEqual(resp.status_code, 502)
        body = resp.get_json()
        self.assertFalse(body["success"])
        self.assertTrue(body["message"])

    def test_route_returns_429_for_quota_limit(self):
        class QuotaClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        raise _FakeRateLimitError()

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service, "_create_openai_client", return_value=QuotaClient()):
            resp = self._post_generate({
                "destination": "Visakhapatnam",
                "start_date": "2026-12-10",
                "end_date": "2026-12-11",
            })

        self.assertEqual(resp.status_code, 429)


class PlannerTruncationAndBatchingTests(unittest.TestCase):
    def _long_trip_params(self, start_date: str = "2026-12-10", end_date: str = "2026-12-16"):
        return {
            "origin": "Vijayawada",
            "destination": "Visakhapatnam",
            "start_date": start_date,
            "end_date": end_date,
            "travelers": 2,
            "budget": 35000,
            "transport": "Train",
            "travel_style": "Family",
            "interests": ["Culture", "Beaches", "Food"],
            "currency": "INR",
        }

    def test_reasoning_model_uses_low_effort_and_retries_on_truncated_response(self):
        calls = []
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class TruncateThenSucceedClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            return _mock_completion(
                                '{"title": "2-Day Trip", "days": [{"day": 1',
                                finish_reason="length",
                                completion_tokens=3800,
                                reasoning_tokens=2900,
                            )
                        return _mock_completion(valid_json, finish_reason="stop", completion_tokens=1100, reasoning_tokens=250)

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service.config, "OPENAI_MODEL", "openai/gpt-oss-120b"), \
             patch.object(planner_service, "_create_openai_client", return_value=TruncateThenSucceedClient()), \
             self.assertLogs(planner_service.logger, level="WARNING") as log_ctx:
            plan = generate_itinerary(self._long_trip_params("2026-12-10", "2026-12-11"))

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["reasoning_effort"], "low")
        self.assertGreater(calls[1]["max_completion_tokens"], calls[0]["max_completion_tokens"])
        self.assertLessEqual(calls[1]["max_completion_tokens"], 65536)
        self.assertEqual(len(plan["days"]), 2)
        logs_text = "\n".join(log_ctx.output)
        self.assertIn("finish_reason=length", logs_text)
        self.assertIn("reasoning_tokens=2900", logs_text)

    def test_non_reasoning_model_omits_reasoning_effort(self):
        calls = []
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class StandardClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        return _mock_completion(valid_json)

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service.config, "OPENAI_MODEL", "gpt-4o-mini"), \
             patch.object(planner_service, "_create_openai_client", return_value=StandardClient()):
            generate_itinerary(self._long_trip_params("2026-12-10", "2026-12-11"))

        self.assertEqual(len(calls), 1)
        self.assertNotIn("reasoning_effort", calls[0])
        self.assertIn("max_completion_tokens", calls[0])

    def test_unsupported_reasoning_and_max_completion_tokens_fallback(self):
        calls = []
        valid_json = json.dumps(_sample_itinerary_dict(2))

        class CompatFallbackClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            raise _FakeBadRequestError(
                                "Unsupported parameter: 'reasoning_effort' and 'max_completion_tokens'"
                            )
                        return _mock_completion(valid_json)

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service.config, "OPENAI_MODEL", "openai/gpt-oss-120b"), \
             patch.object(planner_service, "_create_openai_client", return_value=CompatFallbackClient()):
            plan = generate_itinerary(self._long_trip_params("2026-12-10", "2026-12-11"))

        self.assertEqual(len(calls), 2)
        self.assertNotIn("reasoning_effort", calls[1])
        self.assertNotIn("max_completion_tokens", calls[1])
        self.assertIn("max_tokens", calls[1])
        self.assertEqual(len(plan["days"]), 2)

    def test_multi_day_7_day_trip_batches_and_combines_cleanly(self):
        calls = []

        class BatchClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            batch1 = _sample_itinerary_dict(4, currency="INR", start_day=1)
                            batch1["title"] = "7-Day Family Trip to Visakhapatnam"
                            return _mock_completion(json.dumps(batch1))
                        batch2 = _sample_itinerary_dict(3, currency="INR", start_day=5)
                        batch2["tips"] = ["Carry sunscreen", "Book Borra Caves tickets early"]
                        return _mock_completion(json.dumps(batch2))

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service.config, "OPENAI_MODEL", "openai/gpt-oss-120b"), \
             patch.object(planner_service, "_create_openai_client", return_value=BatchClient()):
            plan = generate_itinerary(self._long_trip_params("2026-12-10", "2026-12-16"))

        self.assertEqual(len(calls), 2)
        self.assertIn("Vijayawada", calls[0]["messages"][1]["content"])
        self.assertIn("35000", calls[0]["messages"][1]["content"])
        self.assertIn("Already planned in earlier days", calls[1]["messages"][1]["content"])
        self.assertEqual([d["day"] for d in plan["days"]], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(
            [d["date"] for d in plan["days"]],
            [
                "2026-12-10",
                "2026-12-11",
                "2026-12-12",
                "2026-12-13",
                "2026-12-14",
                "2026-12-15",
                "2026-12-16",
            ],
        )
        self.assertEqual(plan["total_estimated_cost"], 3500 * 7)
        self.assertEqual(plan["currency"], "INR")
        self.assertEqual(len(plan["tips"]), 3)

    def test_multi_day_batch_failure_does_not_return_partial_or_fabricated_itinerary(self):
        calls = []

        class SecondBatchTruncatedClient:
            class chat:
                class completions:
                    @staticmethod
                    def create(**kwargs):
                        calls.append(kwargs)
                        if len(calls) == 1:
                            return _mock_completion(json.dumps(_sample_itinerary_dict(4, start_day=1)))
                        return _mock_completion('{"title": "cut off', finish_reason="length")

        with patch.object(planner_service.config, "OPENAI_API_KEY", "test-key"), \
             patch.object(planner_service.config, "OPENAI_MODEL", "openai/gpt-oss-120b"), \
             patch.object(planner_service, "_create_openai_client", return_value=SecondBatchTruncatedClient()):
            with self.assertRaises(ItineraryValidationError) as ctx:
                generate_itinerary(self._long_trip_params("2026-12-10", "2026-12-16"))

        # Batch 1 succeeded (1 call) + Batch 2 tried twice (2 calls) = 3 calls max
        self.assertEqual(len(calls), 3)
        self.assertEqual(ctx.exception.category, "truncated_response")


if __name__ == "__main__":
    unittest.main()
