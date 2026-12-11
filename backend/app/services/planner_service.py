import json
import logging
import math
import re
import uuid
from datetime import datetime, timedelta

from config import config
from app.utils.firestore import add_timestamps, get_db

logger = logging.getLogger(__name__)

MAX_TRIP_DAYS = 14
MAX_DAYS_PER_BATCH = 4
MAX_ATTEMPTS_PER_BATCH = 2
REQUEST_TIMEOUT_SECONDS = 22

ITINERARY_JSON_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "title",
        "destination",
        "summary",
        "currency",
        "total_estimated_cost",
        "days",
        "tips",
    ],
    "properties": {
        "title": {"type": "string"},
        "destination": {"type": "string"},
        "summary": {"type": "string"},
        "currency": {"type": "string"},
        "total_estimated_cost": {"type": "number"},
        "days": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "day",
                    "date",
                    "theme",
                    "estimated_daily_cost",
                    "activities",
                ],
                "properties": {
                    "day": {"type": "integer"},
                    "date": {"type": "string"},
                    "theme": {"type": "string"},
                    "estimated_daily_cost": {"type": "number"},
                    "activities": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": [
                                "id",
                                "time",
                                "title",
                                "category",
                                "location",
                                "description",
                                "duration",
                                "estimated_cost",
                                "notes",
                            ],
                            "properties": {
                                "id": {"type": "string"},
                                "time": {"type": "string"},
                                "title": {"type": "string"},
                                "category": {"type": "string"},
                                "location": {"type": "string"},
                                "description": {"type": "string"},
                                "duration": {"type": "string"},
                                "estimated_cost": {"type": "number"},
                                "notes": {"type": "string"},
                            },
                        },
                    },
                },
            },
        },
        "tips": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
}


class PlannerError(Exception):
    """Base error for AI itinerary planning with an HTTP status and safe user message."""

    def __init__(self, user_message: str, status_code: int = 500, detail: str = ""):
        super().__init__(user_message)
        self.user_message = user_message
        self.status_code = status_code
        self.detail = detail or user_message


class PlannerInputError(PlannerError):
    """Raised when request parameters or travel dates are invalid."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(user_message, status_code=400, detail=detail)


class PlannerConfigError(PlannerError):
    """Raised when server AI configuration or credentials are missing/invalid."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(user_message, status_code=503, detail=detail)


class PlannerRateLimitError(PlannerError):
    """Raised when the AI provider returns a rate limit or quota error."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(user_message, status_code=429, detail=detail)


class PlannerTimeoutError(PlannerError):
    """Raised when the AI provider times out."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(user_message, status_code=504, detail=detail)


class PlannerUpstreamError(PlannerError):
    """Raised when the AI provider returns an unrecoverable upstream error."""

    def __init__(self, user_message: str, detail: str = ""):
        super().__init__(user_message, status_code=502, detail=detail)


class ItineraryValidationError(PlannerError):
    """Raised when the AI response is empty, truncated, invalid JSON, or fails schema validation."""

    def __init__(
        self,
        user_message: str,
        detail: str = "",
        category: str = "validation_failed",
    ):
        super().__init__(user_message, status_code=502, detail=detail)
        self.category = category


def _get_model_capabilities(model_name: str) -> dict:
    """
    Return supported completion token limits and reasoning capabilities for the configured model.
    """
    name = (model_name or "").lower().strip()

    if "gpt-oss" in name:
        return {
            "max_completion_tokens": 65536,
            "supports_reasoning_effort": True,
            "recommended_budget_cap": 7500,
        }
    if any(prefix in name for prefix in ("o1", "o3", "o4")):
        return {
            "max_completion_tokens": 32768,
            "supports_reasoning_effort": True,
            "recommended_budget_cap": 8192,
        }
    if any(marker in name for marker in ("deepseek-r1", "qwq", "qwen3", "thinking")):
        return {
            "max_completion_tokens": 16384,
            "supports_reasoning_effort": True,
            "recommended_budget_cap": 8192,
        }
    if "gpt-4o" in name or "gpt-4.1" in name or "gpt-4-turbo" in name:
        return {
            "max_completion_tokens": 16384,
            "supports_reasoning_effort": False,
            "recommended_budget_cap": 8192,
        }
    if "llama-3" in name or "llama3" in name or "mixtral" in name:
        return {
            "max_completion_tokens": 8192,
            "supports_reasoning_effort": False,
            "recommended_budget_cap": 6500,
        }

    return {
        "max_completion_tokens": 8192,
        "supports_reasoning_effort": False,
        "recommended_budget_cap": 6500,
    }


def _compute_completion_token_budget(
    batch_days: int,
    capabilities: dict,
    attempt: int = 1,
) -> int:
    """
    Compute a completion-token budget within model limits and conservative provider TPM quotas.
    """
    model_max = capabilities["max_completion_tokens"]
    soft_cap = min(model_max, capabilities["recommended_budget_cap"])

    # Account for ~350-550 output tokens per day plus low-effort reasoning overhead (~1200 tokens)
    base_budget = 1600 + (batch_days * 1100)
    if attempt > 1:
        base_budget += 2000
        soft_cap = min(model_max, max(soft_cap, 9000))

    return min(soft_cap, max(3500, base_budget))


def _extract_usage_metrics(completion: object) -> dict:
    """Safely extract token usage and reasoning token metrics from an OpenAI-compatible response."""
    usage = getattr(completion, "usage", None)
    if not usage:
        return {
            "prompt_tokens": None,
            "completion_tokens": None,
            "total_tokens": None,
            "reasoning_tokens": None,
        }

    details = getattr(usage, "completion_tokens_details", None)
    reasoning_tokens = getattr(details, "reasoning_tokens", None) if details else None

    return {
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
        "reasoning_tokens": reasoning_tokens,
    }


def _parse_date(date_value: object, field_name: str) -> datetime:
    if not isinstance(date_value, str) or len(date_value.strip()) < 10:
        raise PlannerInputError(f"Invalid '{field_name}'. Expected YYYY-MM-DD date.")
    try:
        return datetime.strptime(date_value.strip()[:10], "%Y-%m-%d")
    except ValueError as exc:
        raise PlannerInputError(
            f"Invalid '{field_name}'. Expected YYYY-MM-DD date."
        ) from exc


def _resolve_trip_parameters(params: dict) -> dict:
    """Validate and normalize planner input parameters while preserving INR budget inputs."""
    if not isinstance(params, dict):
        raise PlannerInputError("Invalid trip parameters payload.")

    destination = (params.get("destination") or params.get("city") or "").strip()
    if not destination:
        raise PlannerInputError("Field 'destination' is required.")

    start_date_raw = params.get("start_date") or params.get("startDate")
    end_date_raw = params.get("end_date") or params.get("endDate")

    start_dt = None
    end_dt = None
    if start_date_raw and end_date_raw:
        start_dt = _parse_date(start_date_raw, "start_date")
        end_dt = _parse_date(end_date_raw, "end_date")
        days = (end_dt - start_dt).days + 1
        if days < 1:
            raise PlannerInputError("Return date must be on or after departure date.")
        if days > MAX_TRIP_DAYS:
            raise PlannerInputError(f"Trip duration cannot exceed {MAX_TRIP_DAYS} days.")
    elif start_date_raw or end_date_raw:
        raise PlannerInputError("Both 'start_date' and 'end_date' are required when specifying dates.")
    elif params.get("days") is not None:
        raw_days = params.get("days")
        if isinstance(raw_days, bool):
            raise PlannerInputError("Field 'days' must be an integer between 1 and 14.")
        try:
            days = int(raw_days)
        except (TypeError, ValueError) as exc:
            raise PlannerInputError("Field 'days' must be an integer between 1 and 14.") from exc
        if days < 1 or days > MAX_TRIP_DAYS:
            raise PlannerInputError(f"Trip duration must be between 1 and {MAX_TRIP_DAYS} days.")
    else:
        days = 3

    raw_travelers = params.get("travelers", 1)
    if isinstance(raw_travelers, bool):
        raise PlannerInputError("Field 'travelers' must be a positive integer.")
    try:
        travelers = int(raw_travelers)
    except (TypeError, ValueError) as exc:
        raise PlannerInputError("Field 'travelers' must be a positive integer.") from exc
    if travelers < 1 or travelers > 50:
        raise PlannerInputError("Field 'travelers' must be between 1 and 50.")

    raw_budget = params.get("budget")
    if raw_budget is None or raw_budget == "":
        budget_display = "Moderate"
        budget_numeric = None
    elif isinstance(raw_budget, (int, float)) and not isinstance(raw_budget, bool):
        if not math.isfinite(raw_budget) or raw_budget <= 0:
            raise PlannerInputError("Field 'budget' must be greater than 0.")
        budget_numeric = float(raw_budget)
        budget_display = f"{round(budget_numeric, 2):g}"
    else:
        budget_str = str(raw_budget).strip()
        try:
            parsed_budget = float(budget_str)
            if not math.isfinite(parsed_budget) or parsed_budget <= 0:
                raise PlannerInputError("Field 'budget' must be greater than 0.")
            budget_numeric = parsed_budget
            budget_display = f"{round(budget_numeric, 2):g}"
        except ValueError:
            budget_numeric = None
            budget_display = budget_str or "Moderate"

    currency = str(params.get("currency") or "INR").strip().upper() or "INR"
    travel_style = str(
        params.get("travel_style") or params.get("travelStyle") or "Balanced"
    ).strip() or "Balanced"

    raw_interests = params.get("interests")
    if isinstance(raw_interests, list):
        interests = [str(item).strip() for item in raw_interests if str(item).strip()]
    elif isinstance(raw_interests, str) and raw_interests.strip():
        interests = [part.strip() for part in raw_interests.split(",") if part.strip()]
    else:
        interests = ["Culture", "Food", "Sightseeing"]

    return {
        "destination": destination,
        "origin": str(params.get("origin") or "").strip(),
        "start_date": start_dt.strftime("%Y-%m-%d") if start_dt else None,
        "end_date": end_dt.strftime("%Y-%m-%d") if end_dt else None,
        "start_dt": start_dt,
        "days": days,
        "travel_style": travel_style,
        "budget_display": budget_display,
        "budget_numeric": budget_numeric,
        "transport": str(params.get("transport") or "Flexible").strip() or "Flexible",
        "interests": interests or ["Culture", "Food", "Sightseeing"],
        "travelers": travelers,
        "currency": currency,
    }


def _strip_markdown_fences(text: str) -> str:
    """Strip Markdown code fences (e.g. ```json ... ```) from an AI text response."""
    cleaned = text.strip()
    fence_match = re.match(r"^```(?:json)?\s*\r?\n([\s\S]*?)\r?\n```\s*$", cleaned, re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()

    inline_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
    if inline_match:
        return inline_match.group(1).strip()

    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip()

    return cleaned


def _looks_truncated_json(text: str) -> bool:
    """Detect unbalanced braces/quotes indicative of a truncated JSON payload."""
    in_string = False
    escape = False
    depth = 0
    saw_open = False

    for ch in text:
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
            continue
        if not in_string:
            if ch == "{":
                depth += 1
                saw_open = True
            elif ch == "}":
                depth -= 1

    return in_string or (saw_open and depth > 0)


def parse_itinerary_json(raw_text: str, finish_reason: str = None) -> dict:
    """
    Parse AI completion text into a JSON dictionary.
    Handles Markdown JSON fences and classifies empty, truncated, and invalid JSON responses.
    """
    if raw_text is None or not isinstance(raw_text, str) or not raw_text.strip():
        if finish_reason == "length":
            raise ItineraryValidationError(
                "AI service returned a truncated itinerary. Please try again.",
                detail="Empty AI content with finish_reason=length",
                category="truncated_response",
            )
        raise ItineraryValidationError(
            "AI service returned an empty itinerary response. Please try again.",
            detail="Empty AI response content",
            category="empty_response",
        )

    cleaned = _strip_markdown_fences(raw_text)
    if not cleaned:
        raise ItineraryValidationError(
            "AI service returned an empty itinerary response. Please try again.",
            detail="Blank content after stripping markdown fences",
            category="empty_response",
        )

    parsed = None
    last_error = None

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        last_error = exc
        first_brace = cleaned.find("{")
        if first_brace != -1 and not _looks_truncated_json(cleaned[first_brace:]):
            try:
                decoder = json.JSONDecoder()
                candidate, trailing_idx = decoder.raw_decode(cleaned[first_brace:])
                trailing = cleaned[first_brace + trailing_idx :].strip()
                if not trailing or not trailing.startswith("{"):
                    parsed = candidate
            except json.JSONDecodeError as inner_exc:
                last_error = inner_exc

    if parsed is None:
        if finish_reason == "length" or _looks_truncated_json(cleaned):
            raise ItineraryValidationError(
                "AI service returned a truncated itinerary. Please try again.",
                detail=f"Truncated JSON response (finish_reason={finish_reason}, len={len(cleaned)}): {last_error}",
                category="truncated_response",
            )
        raise ItineraryValidationError(
            "AI service returned invalid JSON for the itinerary. Please try again.",
            detail=f"Invalid JSON (finish_reason={finish_reason}, len={len(cleaned)}): {last_error}",
            category="invalid_json",
        )

    if not isinstance(parsed, dict):
        raise ItineraryValidationError(
            "AI service returned an unexpected itinerary format. Please try again.",
            detail=f"Expected JSON object at root, got {type(parsed).__name__}",
            category="invalid_json",
        )

    if finish_reason == "length":
        logger.warning(
            "AI itinerary completed JSON parsing despite finish_reason=length (len=%d).",
            len(cleaned),
        )

    return parsed


def _require_non_empty_str(obj: dict, key: str, context: str) -> str:
    val = obj.get(key)
    if not isinstance(val, str) or not val.strip():
        raise ItineraryValidationError(
            "AI service returned an incomplete itinerary. Please try again.",
            detail=f"{context} missing required non-empty string '{key}'",
            category="schema_validation_failed",
        )
    return val.strip()


def _require_non_negative_number(obj: dict, key: str, context: str) -> float:
    val = obj.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ItineraryValidationError(
            "AI service returned invalid expense figures in the itinerary. Please try again.",
            detail=f"{context} field '{key}' must be a non-negative number, got {type(val).__name__}",
            category="schema_validation_failed",
        )
    num = float(val)
    if not math.isfinite(num) or num < 0:
        raise ItineraryValidationError(
            "AI service returned invalid expense figures in the itinerary. Please try again.",
            detail=f"{context} field '{key}' must be finite and >= 0",
            category="schema_validation_failed",
        )
    return round(num, 2)


def validate_itinerary_payload(
    parsed: dict,
    expected_days: int,
    destination: str,
    currency: str,
    start_dt: datetime = None,
    start_day: int = 1,
) -> dict:
    """
    Validate parsed AI itinerary JSON against frontend and Firestore/PDF requirements.
    Supports both full itineraries (start_day=1) and day-wise batches (start_day>=1).
    """
    if not isinstance(parsed, dict):
        raise ItineraryValidationError(
            "AI service returned an invalid itinerary structure. Please try again.",
            detail="Itinerary payload is not a JSON object",
            category="schema_validation_failed",
        )

    title = _require_non_empty_str(parsed, "title", "Itinerary")
    _require_non_empty_str(parsed, "destination", "Itinerary")
    summary = _require_non_empty_str(parsed, "summary", "Itinerary")
    _require_non_empty_str(parsed, "currency", "Itinerary")
    total_estimated_cost = _require_non_negative_number(
        parsed, "total_estimated_cost", "Itinerary"
    )

    raw_days = parsed.get("days")
    if not isinstance(raw_days, list) or len(raw_days) != expected_days:
        actual_count = len(raw_days) if isinstance(raw_days, list) else type(raw_days).__name__
        raise ItineraryValidationError(
            "AI service returned the wrong number of itinerary days. Please try again.",
            detail=f"Expected {expected_days} day(s) starting at day {start_day}, got {actual_count}",
            category="schema_validation_failed",
        )

    end_day = start_day + expected_days - 1
    seen_day_numbers = set()
    validated_days = []

    for idx, day_item in enumerate(raw_days, start=1):
        day_ctx = f"Day entry #{idx}"
        if not isinstance(day_item, dict):
            raise ItineraryValidationError(
                "AI service returned an invalid day entry. Please try again.",
                detail=f"{day_ctx} is not an object",
                category="schema_validation_failed",
            )

        raw_day_num = day_item.get("day")
        if isinstance(raw_day_num, bool) or not isinstance(raw_day_num, int):
            raise ItineraryValidationError(
                "AI service returned invalid day numbering. Please try again.",
                detail=f"{day_ctx} field 'day' must be an integer",
                category="schema_validation_failed",
            )
        if raw_day_num < start_day or raw_day_num > end_day:
            raise ItineraryValidationError(
                "AI service returned out-of-range day numbering. Please try again.",
                detail=f"{day_ctx} field 'day'={raw_day_num} outside {start_day}..{end_day}",
                category="schema_validation_failed",
            )
        if raw_day_num in seen_day_numbers:
            raise ItineraryValidationError(
                "AI service returned duplicate day numbers. Please try again.",
                detail=f"Duplicate day number {raw_day_num}",
                category="schema_validation_failed",
            )
        seen_day_numbers.add(raw_day_num)

        theme = _require_non_empty_str(day_item, "theme", f"Day {raw_day_num}")
        estimated_daily_cost = _require_non_negative_number(
            day_item, "estimated_daily_cost", f"Day {raw_day_num}"
        )

        raw_activities = day_item.get("activities")
        if not isinstance(raw_activities, list) or len(raw_activities) == 0:
            raise ItineraryValidationError(
                "AI service returned a day with no activities. Please try again.",
                detail=f"Day {raw_day_num} missing non-empty 'activities' list",
                category="schema_validation_failed",
            )

        validated_activities = []
        for act_idx, act in enumerate(raw_activities, start=1):
            act_ctx = f"Day {raw_day_num} activity #{act_idx}"
            if not isinstance(act, dict):
                raise ItineraryValidationError(
                    "AI service returned an invalid activity entry. Please try again.",
                    detail=f"{act_ctx} is not an object",
                    category="schema_validation_failed",
                )

            act_title = _require_non_empty_str(act, "title", act_ctx)
            act_time = _require_non_empty_str(act, "time", act_ctx)
            act_location = _require_non_empty_str(act, "location", act_ctx)
            act_desc = _require_non_empty_str(act, "description", act_ctx)
            act_cost = _require_non_negative_number(act, "estimated_cost", act_ctx)

            raw_id = act.get("id")
            act_id = raw_id.strip() if isinstance(raw_id, str) and raw_id.strip() else str(uuid.uuid4())[:8]
            act_category = str(act.get("category") or "Activity").strip() or "Activity"
            act_duration = str(act.get("duration") or "").strip()
            act_notes = str(act.get("notes") or "").strip()

            validated_activities.append({
                "id": act_id,
                "time": act_time,
                "title": act_title,
                "category": act_category,
                "location": act_location,
                "description": act_desc,
                "duration": act_duration,
                "estimated_cost": act_cost,
                "notes": act_notes,
            })

        if start_dt is not None:
            resolved_date = (start_dt + timedelta(days=raw_day_num - 1)).strftime("%Y-%m-%d")
        else:
            raw_date = day_item.get("date")
            resolved_date = raw_date.strip()[:10] if isinstance(raw_date, str) else ""

        validated_days.append({
            "day": raw_day_num,
            "date": resolved_date,
            "theme": theme,
            "estimated_daily_cost": estimated_daily_cost,
            "activities": validated_activities,
        })

    validated_days.sort(key=lambda d: d["day"])

    raw_tips = parsed.get("tips", [])
    if raw_tips is None:
        raw_tips = []
    if not isinstance(raw_tips, list):
        raise ItineraryValidationError(
            "AI service returned an invalid tips list. Please try again.",
            detail="Field 'tips' must be an array of strings",
            category="schema_validation_failed",
        )
    tips = [str(t).strip() for t in raw_tips if isinstance(t, str) and t.strip()]

    return {
        "title": title,
        "destination": destination,
        "summary": summary,
        "currency": currency,
        "total_estimated_cost": total_estimated_cost,
        "days": validated_days,
        "tips": tips,
        "source": "llm_unverified",
    }


def _compute_day_batches(total_days: int, max_batch_size: int = MAX_DAYS_PER_BATCH) -> list:
    """Split total_days into balanced day-range tuples [(start_day, end_day), ...]."""
    if total_days <= max_batch_size:
        return [(1, total_days)]

    num_batches = math.ceil(total_days / max_batch_size)
    base_size, remainder = divmod(total_days, num_batches)
    batches = []
    current = 1
    for idx in range(num_batches):
        size = base_size + (1 if idx < remainder else 0)
        batches.append((current, current + size - 1))
        current += size
    return batches


def _build_planner_prompt(
    resolved: dict,
    batch_start_day: int,
    batch_end_day: int,
    previous_highlights: list = None,
    retry_feedback: str = None,
    compact_mode: bool = False,
) -> str:
    total_days = resolved["days"]
    batch_days = batch_end_day - batch_start_day + 1
    is_batched = batch_days < total_days

    if resolved["start_dt"] is not None:
        b_start_dt = resolved["start_dt"] + timedelta(days=batch_start_day - 1)
        b_end_dt = resolved["start_dt"] + timedelta(days=batch_end_day - 1)
        batch_dates_text = f"{b_start_dt.strftime('%Y-%m-%d')} to {b_end_dt.strftime('%Y-%m-%d')}"
        overall_dates_text = f"{resolved['start_date']} to {resolved['end_date']}"
        example_date = b_start_dt.strftime("%Y-%m-%d")
    else:
        batch_dates_text = f"Days {batch_start_day} to {batch_end_day}"
        overall_dates_text = f"{total_days} day(s)"
        example_date = "YYYY-MM-DD"

    if resolved["budget_numeric"] is not None:
        batch_budget = round(resolved["budget_numeric"] * (batch_days / total_days), 2)
        budget_note = (
            f"Total trip group budget: {resolved['currency']} {resolved['budget_display']}. "
            f"Target proportional cost for Days {batch_start_day}-{batch_end_day}: around {resolved['currency']} {batch_budget:g}."
        )
    else:
        budget_note = (
            f"Budget level: {resolved['budget_display']}. "
            f"Express all estimated costs as total group costs in {resolved['currency']}."
        )

    day_range_note = (
        f"Generate ONLY days {batch_start_day} through {batch_end_day} ({batch_days} day(s)) "
        f"of the overall {total_days}-day trip ({overall_dates_text}). "
        f"Each object in 'days' MUST have sequential 'day' values {list(range(batch_start_day, batch_end_day + 1))}."
        if is_batched
        else f"Exact number of days required in 'days' array: {total_days} (numbered 1 through {total_days})."
    )

    prior_note = ""
    if previous_highlights:
        prior_note = (
            "\nAlready planned in earlier days (do NOT repeat these places): "
            + "; ".join(previous_highlights[-6:])
        )

    verbosity_rule = (
        "Keep every 'description' under 15 words and 'notes' under 8 words, with 3 activities per day."
        if compact_mode
        else "Keep each 'description' concise (1 sentence, <= 22 words), 'notes' brief (<= 12 words), and include 3 realistic activities per day."
    )
    feedback_note = f"\nCorrection required from previous attempt: {retry_feedback}" if retry_feedback else ""

    return (
        f"Create a {total_days}-day travel itinerary for {resolved['destination']}.\n"
        f"Starting location: {resolved['origin'] or 'Not specified'}\n"
        f"Segment dates: {batch_dates_text}\n"
        f"{day_range_note}\n"
        f"Transport: {resolved['transport']}\n"
        f"Travel Style: {resolved['travel_style']}\n"
        f"{budget_note}\n"
        f"Interests: {', '.join(resolved['interests'])}\n"
        f"Travelers: {resolved['travelers']}\n"
        f"All numeric costs (total_estimated_cost, estimated_daily_cost, estimated_cost) must be non-negative numbers in {resolved['currency']}.\n"
        "Never claim verified availability or live prices.\n"
        f"{verbosity_rule}"
        f"{prior_note}\n"
        "Return ONLY a single valid JSON object matching this exact structure with no Markdown fences or extra text:\n"
        "{\n"
        f'  "title": "{total_days}-Day {resolved["travel_style"]} Trip to {resolved["destination"]}",\n'
        f'  "destination": "{resolved["destination"]}",\n'
        '  "summary": "Brief 1-2 sentence overview of the trip",\n'
        f'  "currency": "{resolved["currency"]}",\n'
        '  "total_estimated_cost": 12000,\n'
        '  "days": [\n'
        "    {\n"
        f'      "day": {batch_start_day},\n'
        f'      "date": "{example_date}",\n'
        '      "theme": "Day theme",\n'
        '      "estimated_daily_cost": 4000,\n'
        '      "activities": [\n'
        "        {\n"
        '          "id": "act_1",\n'
        '          "time": "09:00 AM",\n'
        '          "title": "Activity Title",\n'
        '          "category": "Sightseeing",\n'
        '          "location": "Specific place name or landmark",\n'
        '          "description": "Concise activity summary",\n'
        '          "duration": "2 hours",\n'
        '          "estimated_cost": 500,\n'
        '          "notes": "Short practical tip"\n'
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ],\n"
        '  "tips": ["Local tip 1", "Local tip 2"]\n'
        "}"
        f"{feedback_note}"
    )


def _is_json_format_bad_request(exc: Exception) -> bool:
    """Detect provider 400 errors caused by json_validate_failed or unsupported response_format."""
    msg = str(exc).lower()
    return any(
        marker in msg
        for marker in (
            "json_validate_failed",
            "failed to validate json",
            "failed to generate json",
            "response_format",
            "json_schema",
        )
    )


def _is_unsupported_param_bad_request(exc: Exception) -> tuple:
    """Return (has_reasoning_issue, has_max_completion_tokens_issue) from a 400 error message."""
    msg = str(exc).lower()
    return (
        "reasoning_effort" in msg,
        "max_completion_tokens" in msg,
    )


def _classify_openai_error(exc: Exception) -> PlannerError:
    """Map OpenAI-compatible SDK exceptions to safe PlannerError subclasses without leaking secrets."""
    exc_name = type(exc).__name__
    status_code = getattr(exc, "status_code", None)
    msg_lower = str(exc).lower()

    if status_code in (401, 403) or exc_name in ("AuthenticationError", "PermissionDeniedError"):
        logger.error("AI planner authentication/permission failure (status=%s, type=%s).", status_code, exc_name)
        return PlannerConfigError(
            "AI service authentication failed. Please check server AI configuration.",
            detail=f"Upstream auth error ({status_code or exc_name})",
        )

    if status_code == 429 or exc_name == "RateLimitError" or "rate limit" in msg_lower or "quota" in msg_lower:
        logger.warning("AI planner rate limit or quota reached (status=%s, type=%s).", status_code, exc_name)
        return PlannerRateLimitError(
            "AI service quota or rate limit reached. Please wait a moment and try again.",
            detail=f"Upstream rate limit ({status_code or exc_name})",
        )

    if exc_name == "APITimeoutError" or "timed out" in msg_lower or "timeout" in msg_lower:
        logger.warning("AI planner request timed out (type=%s).", exc_name)
        return PlannerTimeoutError(
            "AI service timed out while generating your itinerary. Please try again.",
            detail=f"Upstream timeout ({exc_name})",
        )

    if status_code == 400 or exc_name == "BadRequestError":
        logger.warning(
            "AI planner upstream 400 BadRequest (json_format_issue=%s, type=%s).",
            _is_json_format_bad_request(exc),
            exc_name,
        )
        return PlannerUpstreamError(
            "AI service rejected the itinerary formatting request. Please try again.",
            detail=f"Upstream 400 BadRequest ({exc_name})",
        )

    logger.error("AI planner upstream error (status=%s, type=%s).", status_code, exc_name)
    return PlannerUpstreamError(
        "AI service is temporarily unavailable. Please try again shortly.",
        detail=f"Upstream error ({status_code or exc_name})",
    )


def _create_openai_client():
    from openai import OpenAI

    return OpenAI(
        api_key=config.OPENAI_API_KEY,
        base_url=config.AI_BASE_URL,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )


def _generate_batch_itinerary(
    client,
    resolved: dict,
    capabilities: dict,
    batch_start_day: int,
    batch_end_day: int,
    previous_highlights: list = None,
) -> dict:
    """Generate and validate one day-range batch with bounded retry and token/reasoning diagnostics."""
    batch_days = batch_end_day - batch_start_day + 1
    use_json_schema = True
    use_reasoning_effort = capabilities["supports_reasoning_effort"]
    use_max_completion_tokens = True
    compact_mode = batch_days >= 4
    retry_feedback = None
    last_validation_error = None

    for attempt in range(1, MAX_ATTEMPTS_PER_BATCH + 1):
        token_budget = _compute_completion_token_budget(batch_days, capabilities, attempt=attempt)
        prompt = _build_planner_prompt(
            resolved,
            batch_start_day=batch_start_day,
            batch_end_day=batch_end_day,
            previous_highlights=previous_highlights,
            retry_feedback=retry_feedback,
            compact_mode=compact_mode,
        )

        request_kwargs = {
            "model": config.OPENAI_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a concise travel planning AI assistant. "
                        "Output a single valid JSON object matching the requested itinerary schema, with no extra text."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.35,
        }

        if use_max_completion_tokens:
            request_kwargs["max_completion_tokens"] = token_budget
        else:
            request_kwargs["max_tokens"] = token_budget

        if use_reasoning_effort:
            request_kwargs["reasoning_effort"] = "low"

        if use_json_schema:
            request_kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "travel_itinerary",
                    "strict": True,
                    "schema": ITINERARY_JSON_SCHEMA,
                },
            }

        try:
            completion = client.chat.completions.create(**request_kwargs)
        except Exception as exc:
            status_code = getattr(exc, "status_code", None)
            exc_name = type(exc).__name__
            is_bad_request = status_code == 400 or exc_name == "BadRequestError"
            if attempt < MAX_ATTEMPTS_PER_BATCH and is_bad_request:
                bad_reasoning, bad_max_comp = _is_unsupported_param_bad_request(exc)
                if _is_json_format_bad_request(exc) or bad_reasoning or bad_max_comp:
                    logger.warning(
                        "AI planner batch %d-%d attempt %d/%d hit 400 (%s); "
                        "adjusting request parameters for retry.",
                        batch_start_day,
                        batch_end_day,
                        attempt,
                        MAX_ATTEMPTS_PER_BATCH,
                        exc_name,
                    )
                    if _is_json_format_bad_request(exc):
                        use_json_schema = False
                    if bad_reasoning:
                        use_reasoning_effort = False
                    if bad_max_comp:
                        use_max_completion_tokens = False
                    retry_feedback = "Return ONLY raw JSON matching the exact schema without markdown fences."
                    continue
            raise _classify_openai_error(exc) from exc

        choices = getattr(completion, "choices", None) or []
        first_choice = choices[0] if choices else None
        finish_reason = getattr(first_choice, "finish_reason", None) if first_choice else None
        message_obj = getattr(first_choice, "message", None) if first_choice else None
        raw_text = getattr(message_obj, "content", None) if message_obj else None
        usage = _extract_usage_metrics(completion)

        try:
            parsed = parse_itinerary_json(raw_text, finish_reason=finish_reason)
            validated = validate_itinerary_payload(
                parsed,
                expected_days=batch_days,
                destination=resolved["destination"],
                currency=resolved["currency"],
                start_dt=resolved["start_dt"],
                start_day=batch_start_day,
            )
            logger.info(
                "AI itinerary batch %d-%d succeeded (attempt=%d, finish_reason=%s, "
                "completion_tokens=%s, reasoning_tokens=%s, budget=%d).",
                batch_start_day,
                batch_end_day,
                attempt,
                finish_reason,
                usage["completion_tokens"],
                usage["reasoning_tokens"],
                token_budget,
            )
            return validated
        except ItineraryValidationError as val_err:
            last_validation_error = val_err
            logger.warning(
                "AI itinerary validation failed for batch %d-%d on attempt %d/%d "
                "(category=%s, finish_reason=%s, budget=%d, completion_tokens=%s, "
                "reasoning_tokens=%s, prompt_tokens=%s, response_len=%d): %s",
                batch_start_day,
                batch_end_day,
                attempt,
                MAX_ATTEMPTS_PER_BATCH,
                val_err.category,
                finish_reason,
                token_budget,
                usage["completion_tokens"],
                usage["reasoning_tokens"],
                usage["prompt_tokens"],
                len(raw_text) if isinstance(raw_text, str) else 0,
                val_err.detail,
            )
            if attempt >= MAX_ATTEMPTS_PER_BATCH:
                raise val_err

            if val_err.category == "truncated_response":
                compact_mode = True
                retry_feedback = (
                    f"Previous response truncated (finish_reason={finish_reason}). "
                    f"Make descriptions 10 words max so days {batch_start_day}-{batch_end_day} complete cleanly."
                )
            elif val_err.category in ("empty_response", "invalid_json"):
                use_json_schema = False
                compact_mode = True
                retry_feedback = "Previous response was empty or invalid JSON. Return ONLY a complete valid JSON object."
            else:
                retry_feedback = (
                    f"Previous output failed validation ({val_err.detail}). "
                    f"Return days {list(range(batch_start_day, batch_end_day + 1))} with non-empty activities and numeric costs."
                )

    raise last_validation_error or ItineraryValidationError(
        "AI service returned an invalid itinerary. Please try again.",
        detail="Exhausted bounded generation attempts",
    )


def _combine_itinerary_batches(batch_results: list, resolved: dict) -> dict:
    """Merge validated day-wise batches into one complete, validated itinerary."""
    if len(batch_results) == 1:
        return batch_results[0]

    combined_days = []
    combined_tips = []
    seen_tips = set()

    for batch in batch_results:
        combined_days.extend(batch["days"])
        for tip in batch.get("tips", []):
            norm_tip = tip.strip()
            if norm_tip and norm_tip.lower() not in seen_tips:
                seen_tips.add(norm_tip.lower())
                combined_tips.append(norm_tip)

    combined_days.sort(key=lambda d: d["day"])
    total_estimated_cost = round(
        sum(float(day["estimated_daily_cost"]) for day in combined_days),
        2,
    )

    first_batch = batch_results[0]
    merged_payload = {
        "title": first_batch["title"],
        "destination": resolved["destination"],
        "summary": first_batch["summary"],
        "currency": resolved["currency"],
        "total_estimated_cost": total_estimated_cost,
        "days": combined_days,
        "tips": combined_tips[:6],
    }

    return validate_itinerary_payload(
        merged_payload,
        expected_days=resolved["days"],
        destination=resolved["destination"],
        currency=resolved["currency"],
        start_dt=resolved["start_dt"],
        start_day=1,
    )


def generate_itinerary(params: dict, user_id: str = None) -> dict:
    """
    Generate a validated trip itinerary using the configured OpenAI-compatible AI provider.
    Uses day-wise batching for longer trips and raises typed PlannerError subclasses on failure.
    """
    resolved = _resolve_trip_parameters(params)

    if not config.OPENAI_API_KEY:
        logger.error("AI itinerary generation aborted: AI API key is not configured.")
        raise PlannerConfigError(
            "AI itinerary service is not configured. Please check server AI settings.",
            detail="Missing AI_API_KEY / OPENAI_API_KEY",
        )

    client = _create_openai_client()
    capabilities = _get_model_capabilities(config.OPENAI_MODEL)
    batches = _compute_day_batches(resolved["days"], max_batch_size=MAX_DAYS_PER_BATCH)

    batch_results = []
    previous_highlights = []

    for batch_start_day, batch_end_day in batches:
        batch_result = _generate_batch_itinerary(
            client=client,
            resolved=resolved,
            capabilities=capabilities,
            batch_start_day=batch_start_day,
            batch_end_day=batch_end_day,
            previous_highlights=previous_highlights,
        )
        batch_results.append(batch_result)
        for day_item in batch_result["days"]:
            top_titles = ", ".join(act["title"] for act in day_item["activities"][:2])
            previous_highlights.append(f"Day {day_item['day']}: {top_titles}")

    return _combine_itinerary_batches(batch_results, resolved)


def regenerate_itinerary(trip_id: str, params: dict = None, user_id: str = None) -> dict:
    """
    Regenerate an existing trip itinerary in Firestore and return updated data.
    """
    db = get_db()
    params = params or {}

    if db is not None and trip_id:
        doc_ref = db.collection("trips").document(trip_id)
        doc = doc_ref.get()
        if doc.exists:
            trip_data = doc.to_dict()
            if user_id and trip_data.get("user_id") and trip_data.get("user_id") != user_id:
                raise PermissionError("User does not have permission to modify this trip.")

            merged_params = {
                "origin": params.get("origin") or trip_data.get("origin"),
                "destination": params.get("destination") or trip_data.get("destination"),
                "start_date": params.get("start_date") or trip_data.get("start_date"),
                "end_date": params.get("end_date") or trip_data.get("end_date"),
                "days": params.get("days") or trip_data.get("days"),
                "travel_style": params.get("travel_style") or trip_data.get("travel_style"),
                "budget": params.get("budget") or trip_data.get("budget"),
                "transport": params.get("transport") or trip_data.get("transport"),
                "travelers": params.get("travelers") or trip_data.get("travelers"),
                "interests": params.get("interests") or trip_data.get("interests"),
                "currency": params.get("currency") or trip_data.get("currency", "INR"),
            }
            new_itinerary = generate_itinerary(merged_params, user_id=user_id)

            update_payload = add_timestamps({
                "title": new_itinerary.get("title", trip_data.get("title", "")),
                "itinerary": new_itinerary.get("days", []),
                "summary": new_itinerary.get("summary", ""),
                "total_estimated_cost": new_itinerary.get("total_estimated_cost", 0),
                "currency": new_itinerary.get("currency", "INR"),
                "tips": new_itinerary.get("tips", []),
            }, is_update=True)

            doc_ref.update(update_payload)
            trip_data.update(update_payload)
            trip_data["id"] = trip_id
            return {
                "trip": trip_data,
                "itinerary": new_itinerary,
            }

    itinerary = generate_itinerary(params, user_id=user_id)
    return {
        "trip_id": trip_id,
        "itinerary": itinerary,
    }
