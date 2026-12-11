# SmartJourney AI — reference-inspired upgrade

This revision retains the uploaded React/Vite, Flask, Firebase and research ML code. Core redesigned pages: Dashboard, AI Planner, My Trips, Map & Explore and AI Chat. The LLM generates drafts, not verified travel inventory. No trained ST-GSN checkpoint or base paper was supplied; the existing ML scripts are preserved separately and not deployed as a working recommender. No fabricated accuracy is reported.

## Setup (project administrator)
Use an eligible account holder or college administrator for services with age or account requirements. Do not share private keys in chat or commit them to Git.

1. In Firebase Console, use the existing project or create a project on Spark. Register a Web app, copy the six Firebase configuration fields into frontend/.env (see .env.example). Enable Authentication > Sign-in method > Google; add localhost and the deployed frontend hostname in Authorized domains. Create Cloud Firestore. Review existing rules before publishing the supplied firestore.rules; it allows only own-profile access from clients, and the Flask Admin SDK handles other collections. Back up any existing rules first.
2. An authorized project administrator creates a Firebase Admin service account credential via Project settings > Service accounts; store the complete JSON in backend FIREBASE_SERVICE_ACCOUNT_JSON, not in the frontend. Set FIREBASE_PROJECT_ID. Secure and rotate this credential if exposed.
3. Configure an approved OpenAI-compatible LLM provider with AI_API_KEY, AI_BASE_URL and AI_MODEL. A college administrator may evaluate a free-tier provider such as Groq (18+ cloud account requirement). Check the available models and quotas before selecting. The OpenAI API itself is not guaranteed free. No key is required to inspect source.
4. Optional: OpenWeather API key for actual weather. Google Maps/Places keys are optional; Google Maps generally requires billing. The current Places backend uses legacy endpoints; ensure your project supports these before using them, otherwise migrate to Places API (New). Without maps keys the app shows an interactive OSM overview and external Google Maps search link, not embedded route calculation.

## Local setup
Python 3.12 recommended. From backend: `python -m venv .venv`, activate it, `pip install -r requirements.txt`, copy `.env.example` to `.env` and set the configuration, then `python run.py`. From frontend: `npm install`, copy `.env.example` to `.env`, set your Firebase values and `VITE_API_BASE_URL=http://localhost:5000`, then `npm run dev`. Visit http://localhost:5173. Backend health: http://localhost:5000/api/health.

## Vercel deployment (two projects, same repository)
- Import the cleaned repository into GitHub privately. Create a Vercel project with root `backend`, Flask framework, Python runtime. The `index.py` and `pyproject.toml` identify the Flask app. Add the backend environment variables via Project Settings > Environment Variables. Deploy and check `/api/health`.
- Create another Vercel project with root `frontend`, framework Vite, install `npm install`, build `npm run build`, output `dist`. Set all VITE_FIREBASE_* configuration fields and `VITE_API_BASE_URL=https://YOUR-BACKEND.vercel.app` (no trailing /api needed). Optional browser Maps key must be referrer restricted. Deploy. The frontend rewrite supports React routes.
- Set backend FRONTEND_URL to the exact frontend deployment origin and redeploy backend. Add frontend hostname to Firebase Authentication authorized domains. Do not put AI or service-account credentials into VITE_* variables.
- Verify Google login, planner with a future date range, save to trips, refresh, PDF download, AI chat, user separation, map and error handling. Quotas and Vercel runtime limits apply. Hosting requires eligible accounts; Vercel Hobby is intended for personal noncommercial usage.

## ML research
Install ml/requirements.txt in a separate research environment (e.g. approved college compute). Inspect ml/datasets/README.md and the existing train/evaluate scripts. The uploaded project has no checkpoint or actual IEEE paper. Model fidelity, evaluation and deployment remain pending. Do not claim LLM outputs are ST-GSN predictions. The original predictor integration is incomplete.

## Verification and remaining work
Python syntax compilation passed. npm dependency cache was unavailable in the editing environment, so no frontend build or end-to-end live testing was completed. No external accounts were configured or deployment performed. Other inherited pages and backend routes still require integration/security testing (including booking, reviews, preferences, support, and recommendation endpoints); no live booking or automatic route optimization is claimed. Firebase Storage is not needed for the core demo; PDF is downloaded directly from Flask. Some original service implementations are retained but not used by redesigned pages.
