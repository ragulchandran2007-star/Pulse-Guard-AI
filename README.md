# Workshop Machine Failure Forecaster (PulseGuard AI)

A real-time predictive maintenance web platform built with **FastAPI**, **PostgreSQL**, **Scikit-learn**, **WebSockets**, **Chart.js**, and a responsive 9-page industrial SaaS interface.

## Features
- **Real-Time Sensor Monitoring:** Streams temperature, vibration, load, and operating hours over WebSockets (`/ws/live`).
- **Strict Data Source Separation:**
  - `ai4i_benchmark` — Offline UCI AI4I 2020 dataset (`data/raw/ai4i2020.csv`) used strictly for ML training & evaluation.
  - `simulated` — Reproducible, seeded sensor simulator (`normal`, `bearing_wear`, `cooling_failure`, `overload`).
  - `physical_iot` — Future hardware sensors (protected by optional `X-API-Key` header).
- **Real-Only ML Predictions:** Trained Scikit-learn `Pipeline` (`SimpleImputer` + `StandardScaler` + `RandomForestClassifier`) evaluated with a chronological 80/20 split and `TimeSeriesSplit(n_splits=5)`. Zero hardcoded probabilities.
- **Maintenance Feedback Loop:** Logging maintenance resets `hours_since_last_maintenance` and increments `maintenance_count` for subsequent predictions.
- **Intelligent Inspection Scheduler:** Prioritizes highest failure risk and assigns available technicians without overlapping slots.
- **9-Page Industrial SaaS UI:** Dark/Light themes, live Chart.js streams, alerts inbox, reports CSV export, and settings.

## Local Setup (Windows PowerShell)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
Copy-Item .env.example .env
# Edit .env and set DATABASE_URL to your PostgreSQL connection string

# 4. Initialize PostgreSQL tables
python -m backend.db.init_db

# 5. Train ML model on AI4I 2020 benchmark dataset
python -m backend.ml.train

# 6. Run automated tests
pytest -v

# 7. Start the server
uvicorn backend.main:app --reload
```

Open:
- **Dashboard:** `http://127.0.0.1:8000/`
- **Interactive API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

## Deploying to Render
1. Push this repository to GitHub (confirm `.env` is **not** committed).
2. In Render, create a **New Web Service** connected to your GitHub repo (or use `render.yaml`).
3. Set `DATABASE_URL` in Render Environment Variables to your **Internal** Render PostgreSQL URL (or Neon URL).
4. Remember: Render's free web service sleeps after 15 minutes of inactivity, and Render's free PostgreSQL database expires after 30 days.
