Purplle Store Intelligence — Hackathon

Starter scaffold for the Purplle Tech Challenge 2026 Round 2 submission. Uses:
- Detection: `ultralytics` (YOLOv8) (stub included)
- Tracking: placeholder for `ByteTrack`/StrongSORT
- Streaming: `aiokafka` (Kafka) with HTTP fallback
- API: `FastAPI` (backend ingestion + events store)
- Dashboard: `Streamlit` (quick demo)

Quick start (without Kafka):

1. Create a Python venv and activate it

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Start the API server

```powershell
uvicorn src.app.main:app --reload --port 8000
```

3. In another terminal run the dashboard

```powershell
streamlit run src.dashboard.streamlit_app.py
```

Repo layout:
- `src/app` — FastAPI app and endpoints
- `src/detector` — detection & tracking stubs
- `src/streamer` — Kafka producer/consumer stubs
- `src/dashboard` — Streamlit dashboard
- `src/schema` — pydantic event schema

Next steps: wire the detector to process CCTV frames, enable Kafka, implement tracker, add anomaly rules, and containerize.

Docker & full demo (optional):

1. Start the stack (builds the app image and brings up Kafka):

```powershell
docker-compose up --build
```

2. The app will be available on `http://localhost:8000` and the Streamlit dashboard on port `8501` if run locally.

Notes:
- This scaffold includes a simple analytics engine (`src/app/analytics.py`) computing dwell and crowding anomalies.
- The runner `src/run/process_frames.py` processes a folder of frames and sends events to `/ingest`.

Run tests:

```powershell
pytest -q
```

Submission:
- Don't include video files or dataset in the repository. Include `REPORT.md`, `README.md`, and code only.


