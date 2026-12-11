import os
import logging
from config import config
from app.utils.firestore import get_user_doc, get_db

logger = logging.getLogger(__name__)

# Curated POI catalogs per major destination and category for cold-start and fallback
CURATED_POIS = {
    "default": [
        {"id": "p_default_1", "name": "Historic Old Town & Market", "category": "culture", "rating": 4.8, "tags": ["history", "architecture", "shopping"], "lat": 48.8566, "lng": 2.3522},
        {"id": "p_default_2", "name": "City Art & Culture Museum", "category": "culture", "rating": 4.7, "tags": ["art", "museum", "indoor"], "lat": 48.8606, "lng": 2.3376},
        {"id": "p_default_3", "name": "Central Botanical Gardens", "category": "nature", "rating": 4.6, "tags": ["parks", "nature", "relaxation"], "lat": 48.8412, "lng": 2.3562},
        {"id": "p_default_4", "name": "Gourmet Artisan Food Hall", "category": "foodie", "rating": 4.9, "tags": ["dining", "street_food", "local_cuisine"], "lat": 48.8647, "lng": 2.3653},
        {"id": "p_default_5", "name": "Panoramic City Viewpoint", "category": "adventure", "rating": 4.8, "tags": ["views", "photography", "outdoors"], "lat": 48.8867, "lng": 2.3431},
        {"id": "p_default_6", "name": "Scenic Riverfront Promenade", "category": "relaxation", "rating": 4.5, "tags": ["walking", "views", "scenic"], "lat": 48.8530, "lng": 2.3499},
        {"id": "p_default_7", "name": "Bustling Artisan Shopping District", "category": "shopping", "rating": 4.6, "tags": ["crafts", "fashion", "boutiques"], "lat": 48.8575, "lng": 2.3610},
    ]
}


def _try_st_gsn_inference(user_id: str, destination: str = None, top_k: int = 10):
    """
    Attempt to run Spatio-Temporal Graph Sequence Network (ST-GSN) model inference.
    Checks for PyTorch weights in ML directory and attempts dynamic forward pass.
    Returns list of POI dicts if successful, otherwise None.
    """
    model_path = config.ML_MODEL_PATH
    if not os.path.exists(model_path):
        logger.info("ST-GSN checkpoint not found at %s. Proceeding to preference-based fallback.", model_path)
        return None

    try:
        import torch
        logger.info("ST-GSN checkpoint found at %s. Attempting inference.", model_path)

        # Check if inference module is implemented in ml/inference
        try:
            from ml.inference.predictor import STGSNPredictor
            predictor = STGSNPredictor(checkpoint_path=model_path)
            recommendations = predictor.predict(user_id=user_id, destination=destination, top_k=top_k)
            if recommendations:
                for poi in recommendations:
                    poi["method"] = "st-gsn"
                    poi["explanation"] = generate_explanation(user_id, poi, method="st-gsn")
                return recommendations
        except (ImportError, Exception) as inner_e:
            logger.debug("ST-GSN specialized predictor module not directly loadable: %s", inner_e)

        # Attempt generic torch checkpoint inspection
        checkpoint = torch.load(model_path, map_location="cpu")
        logger.info("Loaded ST-GSN checkpoint keys: %s", list(checkpoint.keys()) if isinstance(checkpoint, dict) else "tensor")
        # If successfully inspected but higher-level pipeline is in progress, return None to trigger safe fallback
        return None

    except Exception as e:
        logger.warning("ST-GSN model loading encountered an issue: %s. Falling back.", e)
        return None


def generate_explanation(user_id: str, poi: dict, method: str = "preference") -> str:
    """
    Generate Explainable AI (XAI) rationale for a recommended Point of Interest.
    Labels heuristic explanations clearly as 'preference-based'.
    """
    poi_name = poi.get("name", "This attraction")
    rating = poi.get("rating", 4.5)
    category = poi.get("category", "sightseeing")
    tags = poi.get("tags", [])

    if method == "st-gsn":
        return (
            f"[ST-GSN Spatio-Temporal Model] '{poi_name}' is prioritized due to strong sequential "
            f"trajectory alignment and optimal spatial proximity from previous travel paths."
        )

    # Preference-based (heuristic fallback)
    tag_str = ", ".join(tags[:2]) if tags else category
    return (
        f"[Preference-Based] '{poi_name}' matches your interests in {tag_str} "
        f"and boasts high traveler satisfaction ({rating} ★)."
    )


def cold_start_recommendations(preferences: dict = None, destination: str = None, top_k: int = 10) -> list:
    """
    Generate cold-start recommendations for new or unprofiled users based on stated preferences.
    - preferences: dictionary with keys like 'interests' (list), 'budget' (str), 'pace' (str)
    """
    preferences = preferences or {}
    user_interests = [i.lower() for i in preferences.get("interests", ["culture", "foodie", "nature"])]

    catalog = CURATED_POIS.get("default", [])
    scored_pois = []

    for item in catalog:
        poi = dict(item)
        score = poi.get("rating", 4.0)

        # Boost score if category or tags match user preferences
        if poi.get("category") in user_interests:
            score += 1.5
        for tag in poi.get("tags", []):
            if tag.lower() in user_interests:
                score += 0.8

        poi["recommendation_score"] = round(score, 2)
        poi["method"] = "preference-based"
        poi["explanation"] = generate_explanation("", poi, method="preference-based")
        scored_pois.append(poi)

    # Sort descending by recommendation score
    scored_pois.sort(key=lambda x: x["recommendation_score"], reverse=True)
    return scored_pois[:top_k]


def preference_based_recommendations(user_id: str, destination: str = None, preferences: dict = None, top_k: int = 10) -> list:
    """
    Heuristic recommendation fallback using user profile preferences stored in Firestore,
    or explicitly passed preferences.
    """
    effective_prefs = preferences or {}

    # Attempt to load preferences from Firestore user document if user_id is provided
    if user_id:
        user_doc = get_user_doc(user_id)
        if user_doc and "preferences" in user_doc:
            effective_prefs = {**user_doc.get("preferences", {}), **effective_prefs}

    return cold_start_recommendations(preferences=effective_prefs, destination=destination, top_k=top_k)


def get_recommendations(user_id: str, destination: str = None, preferences: dict = None, top_k: int = 10) -> list:
    """
    Main recommendation dispatch:
    1. Tries ST-GSN model first.
    2. Falls back to preference-based recommendations if ST-GSN is unavailable or fails.
    """
    # 1. Try ST-GSN
    st_gsn_results = _try_st_gsn_inference(user_id=user_id, destination=destination, top_k=top_k)
    if st_gsn_results:
        logger.info("Returning %d ST-GSN recommendations for user %s", len(st_gsn_results), user_id)
        return st_gsn_results

    # 2. Fall back to preference-based heuristic
    logger.info("Using preference-based recommendation fallback for user %s", user_id)
    return preference_based_recommendations(
        user_id=user_id,
        destination=destination,
        preferences=preferences,
        top_k=top_k
    )
