import os
import sys
from pathlib import Path

# Add backend directory to Python path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# Load environment variables
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from config import config
from app import create_app

app = create_app()

if __name__ == "__main__":
    print(f"Starting SmartJourney AI backend on {config.HOST}:{config.PORT} (debug={config.DEBUG})")
    app.run(
        host=config.HOST,
        port=config.PORT,
        debug=config.DEBUG
    )
