import os
import json
import logging
from flask import Flask, jsonify
from flask_cors import CORS
import firebase_admin
from firebase_admin import credentials
from config import config

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

_firebase_initialized = False


def init_firebase():
    """
    Initialize Firebase Admin SDK.
    Checks for the service account file and skips gracefully if missing.
    """
    global _firebase_initialized

    if _firebase_initialized or (firebase_admin._apps and len(firebase_admin._apps) > 0):
        _firebase_initialized = True
        return True

    service_account_path = config.FIREBASE_SERVICE_ACCOUNT_PATH
    project_id = config.FIREBASE_PROJECT_ID

    if os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON"):
        try:
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(
                credentials.Certificate(json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT_JSON"])),
                options,
            )
            _firebase_initialized = True
            return True
        except Exception:
            logger.error("Invalid Firebase service account configuration")
            return False
    if service_account_path and os.path.exists(service_account_path):
        try:
            cred = credentials.Certificate(service_account_path)
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(cred, options)
            _firebase_initialized = True
            logger.info("Firebase Admin SDK successfully initialized using service account: %s", service_account_path)
            return True
        except Exception as e:
            logger.warning("Error initializing Firebase Admin SDK with service account: %s", e)
            _firebase_initialized = False
            return False
    elif project_id:
        try:
            # Fall back to application default credentials if project_id is provided
            firebase_admin.initialize_app(options={"projectId": project_id})
            _firebase_initialized = True
            logger.info("Firebase Admin SDK initialized using application default credentials.")
            return True
        except Exception as e:
            logger.warning("Error initializing Firebase Admin SDK with default credentials: %s", e)
            _firebase_initialized = False
            return False
    else:
        logger.warning(
            "Firebase service account not found at '%s' and no project ID configured. "
            "Skipping Firebase initialization gracefully.",
            service_account_path
        )
        _firebase_initialized = False
        return False


def is_firebase_initialized():
    """Check if Firebase Admin is currently initialized."""
    global _firebase_initialized
    if _firebase_initialized or (firebase_admin._apps and len(firebase_admin._apps) > 0):
        _firebase_initialized = True
        return True
    return False


def create_app():
    """Flask application factory."""
    app = Flask(__name__)
    app.config.from_object(config)

    # Initialize CORS (supports comma-separated FRONTEND_URL values and strips trailing slashes)
    configured_origins = [
        origin.strip().rstrip("/")
        for origin in str(config.FRONTEND_URL or "").split(",")
        if origin.strip()
    ]
    allowed_origins = [
        *configured_origins,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ]
    # Remove duplicates
    allowed_origins = list(dict.fromkeys(allowed_origins))

    CORS(
        app,
        resources={r"/*": {"origins": allowed_origins}},
        supports_credentials=True,
        allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
    )

    # Initialize Firebase Admin SDK (skip gracefully if missing)
    init_firebase()

    # Root & health check endpoints
    @app.route("/", methods=["GET"])
    def root_status():
        return jsonify({
            "status": "healthy",
            "service": "SmartJourney AI Backend",
            "health": "/api/health",
            "firebase_initialized": is_firebase_initialized()
        }), 200

    @app.route("/api/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "healthy",
            "service": "SmartJourney AI Backend",
            "firebase_initialized": is_firebase_initialized()
        }), 200

    # Register blueprints from app.routes if they exist
    register_blueprints(app)

    return app


def register_blueprints(app):
    """
    Dynamically discover and register all route blueprints from app.routes.
    """
    try:
        import importlib
        import pkgutil
        import app.routes as routes_pkg

        for _, module_name, is_pkg in pkgutil.iter_modules(routes_pkg.__path__):
            try:
                mod = importlib.import_module(f"app.routes.{module_name}")
                # Look for blueprint instances
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if hasattr(attr, "__class__") and attr.__class__.__name__ == "Blueprint":
                        app.register_blueprint(attr)
                        logger.info("Registered blueprint: %s from app.routes.%s", attr.name, module_name)
            except Exception as e:
                logger.warning("Could not register blueprint from app.routes.%s: %s", module_name, e)
    except Exception as e:
        logger.debug("No route blueprints to register: %s", e)
