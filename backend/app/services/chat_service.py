import json
import logging
import uuid
from config import config
from app.utils.firestore import get_db, add_timestamps, get_timestamp
from app.services.weather_service import get_current_weather, get_forecast
from app.services.places_service import search_places, get_nearby
from app.services.maps_service import calculate_distance, get_route

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are SmartJourney AI, an elite, helpful, and empathetic AI travel companion and itinerary planner.
Your capabilities:
1. Provide personalized travel advice, destination recommendations, and cultural etiquette.
2. Recommend points of interest (attractions, restaurants, hotels) matching user budget, style, and constraints.
3. Suggest daily schedules factoring in weather conditions, travel pace, and geographical proximity.
4. Provide explainable recommendations (XAI), explaining WHY a place is suggested based on user interests, convenience, or popularity.
5. Search places, check real-time weather forecasts, and estimate transit routes using available tools.

Always maintain a knowledgeable, warm, and inspiring tone. When providing recommendations, be transparent, structured, and practical.
"""

CHAT_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Fetch current weather or forecast for a destination city.",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "Name of the city (e.g. 'Tokyo', 'Paris')"
                    },
                    "days": {
                        "type": "integer",
                        "description": "Number of forecast days (1 to 5). Default is 5.",
                        "default": 5
                    }
                },
                "required": ["city"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_places",
            "description": "Search for attractions, hotels, restaurants, or points of interest.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Search query, e.g. 'top museums in Rome' or 'seafood restaurants in Barcelona'"
                    },
                    "place_type": {
                        "type": "string",
                        "description": "Optional type: 'tourist_attraction', 'restaurant', 'lodging', 'cafe'",
                        "enum": ["tourist_attraction", "restaurant", "lodging", "cafe", "museum"]
                    }
                },
                "required": ["query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "calculate_route",
            "description": "Calculate distance, travel time, and route between two locations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "origin": {
                        "type": "string",
                        "description": "Starting location or address"
                    },
                    "destination": {
                        "type": "string",
                        "description": "Ending location or address"
                    },
                    "mode": {
                        "type": "string",
                        "description": "Travel mode: 'driving', 'walking', 'transit', 'bicycling'",
                        "enum": ["driving", "walking", "transit", "bicycling"],
                        "default": "driving"
                    }
                },
                "required": ["origin", "destination"]
            }
        }
    }
]


def _execute_tool_call(tool_name: str, arguments: dict):
    """Execute local services corresponding to OpenAI tool calls."""
    try:
        if tool_name == "get_weather":
            city = arguments.get("city", "")
            days = arguments.get("days", 5)
            if days <= 1:
                return get_current_weather(city)
            return get_forecast(city, days=days)

        elif tool_name == "search_places":
            query = arguments.get("query", "")
            place_type = arguments.get("place_type")
            return search_places(query=query, place_type=place_type)

        elif tool_name == "calculate_route":
            origin = arguments.get("origin", "")
            destination = arguments.get("destination", "")
            mode = arguments.get("mode", "driving")
            return calculate_distance(origin=origin, destination=destination, mode=mode)

        else:
            return {"error": f"Unknown tool: {tool_name}"}
    except Exception as e:
        logger.error("Error executing tool %s: %s", tool_name, e)
        return {"error": f"Failed to execute tool {tool_name}: {str(e)}"}


def _get_conversation_history(conversation_id: str, limit: int = 10) -> list:
    """Retrieve recent chat history from Firestore if available."""
    db = get_db()
    if not db or not conversation_id:
        return []

    try:
        messages_ref = (
            db.collection("conversations")
            .document(conversation_id)
            .collection("messages")
            .order_by("created_at")
            .limit_to_last(limit)
        )
        docs = messages_ref.stream()
        history = []
        for doc in docs:
            d = doc.to_dict()
            role = d.get("role", "user")
            content = d.get("content", "")
            if content and role in ("user", "assistant"):
                history.append({"role": role, "content": content})
        return history
    except Exception as e:
        logger.warning("Could not load conversation history from Firestore: %s", e)
        return []


def _save_message_to_firestore(conversation_id: str, user_id: str, role: str, content: str):
    """Store message into Firestore conversation messages subcollection."""
    db = get_db()
    if not db or not conversation_id:
        return

    try:
        conv_ref = db.collection("conversations").document(conversation_id)
        conv_doc = conv_ref.get()
        if not conv_doc.exists:
            conv_ref.set(add_timestamps({
                "conversation_id": conversation_id,
                "user_id": user_id,
                "title": content[:40] if role == "user" else "Travel Planning Chat",
                "updated_at": get_timestamp()
            }))
        else:
            conv_ref.update({"updated_at": get_timestamp()})

        conv_ref.collection("messages").add(add_timestamps({
            "user_id": user_id,
            "role": role,
            "content": content
        }))
    except Exception as e:
        logger.error("Failed to store message in Firestore: %s", e)


def chat(user_id: str, message: str, conversation_id: str = None) -> dict:
    """
    Process a chat message using OpenAI GPT model with tool calling.
    - user_id: user identifier
    - message: user message text
    - conversation_id: optional existing conversation thread ID
    """
    if not conversation_id:
        conversation_id = str(uuid.uuid4())

    api_key = config.OPENAI_API_KEY
    if not api_key:
        fallback_reply = (
            "Hello! I am SmartJourney AI, your personal travel planner. "
            "Currently, the OpenAI API key is not configured in the backend environment. "
            "Once configured with OPENAI_API_KEY, I can assist you with interactive itinerary generation, "
            "real-time place recommendations, weather forecasts, and route planning!"
        )
        _save_message_to_firestore(conversation_id, user_id, "user", message)
        _save_message_to_firestore(conversation_id, user_id, "assistant", fallback_reply)
        return {
            "conversation_id": conversation_id,
            "reply": fallback_reply,
            "warning": "OPENAI_API_KEY is not configured.",
            "tool_calls": []
        }

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=config.AI_BASE_URL, timeout=25, max_retries=0)

        # Retrieve prior context
        history = _get_conversation_history(conversation_id)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history)
        messages.append({"role": "user", "content": message})

        # Save incoming user message
        _save_message_to_firestore(conversation_id, user_id, "user", message)

        # Initial call to OpenAI
        response = client.chat.completions.create(
            model=config.OPENAI_MODEL,
            messages=messages,
            tools=CHAT_TOOLS,
            tool_choice="auto",
            temperature=0.7,
            max_tokens=1000
        )

        response_message = response.choices[0].message
        executed_tools = []

        # Check if the model requested function tool calls
        if response_message.tool_calls:
            # Append assistant message with tool calls
            messages.append(response_message)

            for tool_call in response_message.tool_calls:
                func_name = tool_call.function.name
                func_args = {}
                try:
                    func_args = json.loads(tool_call.function.arguments)
                except Exception:
                    pass

                tool_result = _execute_tool_call(func_name, func_args)
                executed_tools.append({
                    "tool": func_name,
                    "arguments": func_args,
                    "result": tool_result
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(tool_result)
                })

            # Send back tool outputs to get the final assistant answer
            second_response = client.chat.completions.create(
                model=config.OPENAI_MODEL,
                messages=messages,
                temperature=0.7,
                max_tokens=1000
            )
            final_reply = second_response.choices[0].message.content or "Here is what I found for your journey."
        else:
            final_reply = response_message.content or "I am ready to help you plan your journey!"

        # Save assistant answer to Firestore
        _save_message_to_firestore(conversation_id, user_id, "assistant", final_reply)

        return {
            "conversation_id": conversation_id,
            "reply": final_reply,
            "tool_calls": executed_tools
        }

    except Exception as e:
        logger.error("Error communicating with OpenAI: %s", e)
        err_msg = (
            f"I encountered an error processing your request with the AI service: {str(e)}. "
            "Please check backend logs or try again shortly."
        )
        return {
            "conversation_id": conversation_id,
            "reply": err_msg,
            "error": str(e)
        }
