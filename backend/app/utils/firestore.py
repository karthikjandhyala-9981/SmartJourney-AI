import logging
from datetime import datetime, timezone
from app import is_firebase_initialized

logger = logging.getLogger(__name__)

_firestore_client = None


def get_db():
    """
    Get or initialize the Google Cloud Firestore client.
    Returns None if Firebase is not initialized.
    """
    global _firestore_client
    if _firestore_client is not None:
        return _firestore_client

    if not is_firebase_initialized():
        logger.warning("Firestore client requested but Firebase is not initialized.")
        return None

    try:
        from firebase_admin import firestore
        _firestore_client = firestore.client()
        return _firestore_client
    except Exception as e:
        logger.error("Failed to acquire Firestore client: %s", e)
        return None


def get_timestamp():
    """Return an ISO 8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def add_timestamps(data: dict, is_update: bool = False) -> dict:
    """
    Add created_at and updated_at timestamps to a dictionary.
    """
    now = get_timestamp()
    data = dict(data)
    if not is_update and "created_at" not in data:
        data["created_at"] = now
    data["updated_at"] = now
    return data


def get_collection(name: str):
    """
    Get a Firestore collection reference by name.
    Returns None if Firestore is not available.
    """
    db = get_db()
    if db is None:
        return None
    return db.collection(name)


def get_user_doc(uid: str):
    """
    Retrieve user document from Firestore by UID.
    Returns dict or None.
    """
    db = get_db()
    if db is None:
        logger.warning("Firestore unavailable for get_user_doc(%s)", uid)
        return None

    try:
        doc_ref = db.collection("users").document(uid)
        doc = doc_ref.get()
        if doc.exists:
            data = doc.to_dict()
            data["id"] = doc.id
            return data
        return None
    except Exception as e:
        logger.error("Error retrieving user document %s: %s", uid, e)
        return None


def create_user_doc(uid: str, data: dict):
    """
    Create or merge a user document in Firestore.
    """
    db = get_db()
    if db is None:
        logger.warning("Firestore unavailable for create_user_doc(%s)", uid)
        return None

    try:
        doc_ref = db.collection("users").document(uid)
        payload = add_timestamps(data, is_update=False)
        doc_ref.set(payload, merge=True)
        return payload
    except Exception as e:
        logger.error("Error creating/updating user doc %s: %s", uid, e)
        return None
