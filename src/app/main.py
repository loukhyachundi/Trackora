import asyncio
from datetime import datetime
from typing import Deque, Optional

from fastapi import FastAPI, BackgroundTasks
from pydantic import BaseModel
from collections import deque
from src.schema.event_schema import Event
from src.app import analytics
from src.app import db as events_db
from src.run.process_frames import process_video

app = FastAPI(title="Purplle Store Intelligence API")

stream_status = {
    'active': False,
    'status': 'idle',
    'current_source': None,
    'start_time': None,
    'last_event_received': None,
    'events_buffered': 0,
    'last_error': None,
}


class VideoIngestRequest(BaseModel):
    source: str
    camera_id: str = 'CAM_1'
    frame_step: int = 1
    max_frames: int = 100
    source_type: Optional[str] = 'file'

# In-memory recent events buffer (simple demo)
RECENT_EVENTS_MAX = 1000
recent_events: Deque[Event] = deque(maxlen=RECENT_EVENTS_MAX)


@app.on_event("startup")
async def startup_event():
    analytics.init_engine()
    events_db.init_db()


async def ingest_video_task(source: str, camera_id: str, frame_step: int, max_frames: int):
    stream_status.update(
        {
            'active': True,
            'status': 'ingesting',
            'current_source': source,
            'start_time': datetime.utcnow().isoformat(),
            'last_error': None,
        }
    )
    try:
        await asyncio.to_thread(process_video, source, camera_id=camera_id, frame_step=frame_step, max_frames=max_frames)
        stream_status['status'] = 'completed'
    except Exception as exc:
        stream_status['status'] = 'error'
        stream_status['last_error'] = str(exc)
    finally:
        stream_status['active'] = False
        stream_status['events_buffered'] = len(recent_events)


@app.get("/")
async def root():
    return {
        "status": "ok",
        "service": "Store Intelligence API",
        "description": "Use /events/recent to get the latest events, /metrics for analytics, and /anomalies for anomalies.",
    }


@app.get("/health")
async def health():
    return {"status": "healthy", "timestamp": datetime.utcnow().isoformat()}


@app.post("/ingest", status_code=201)
async def ingest_event(event: Event, background_tasks: BackgroundTasks):
    """Ingest an event (from detector/producer)."""
    recent_events.appendleft(event)
    stream_status.update(
        {
            'last_event_received': datetime.utcnow().isoformat(),
            'events_buffered': len(recent_events),
        }
    )
    # process analytics in background
    background_tasks.add_task(analytics.process_event, event.dict())
    # persist event
    background_tasks.add_task(events_db.save_event, event.dict())
    return {"status": "ok", "received": event.event_id}


@app.post('/ingest/video')
async def ingest_video(request: VideoIngestRequest, background_tasks: BackgroundTasks):
    background_tasks.add_task(
        ingest_video_task,
        request.source,
        request.camera_id,
        request.frame_step,
        request.max_frames,
    )
    return {
        'status': 'started',
        'source': request.source,
        'camera_id': request.camera_id,
        'frame_step': request.frame_step,
        'max_frames': request.max_frames,
    }


@app.get('/events/recent')
async def get_recent_events(limit: int = 50):
    """Return recent events (most recent first)."""
    items = list(recent_events)[:limit]
    return {"count": len(items), "events": items}


@app.get('/metrics')
async def get_metrics():
    return analytics.get_metrics()


@app.get('/stream/status')
async def get_stream_status():
    return stream_status


@app.get('/status')
async def get_status():
    return stream_status


@app.get('/info')
async def get_info():
    return {
        'status': 'ok',
        'endpoints': [
            '/',
            '/health',
            '/ingest',
            '/ingest/video',
            '/events/recent',
            '/metrics',
            '/stream/status',
            '/status',
            '/anomalies',
        ],
    }


from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


@app.exception_handler(StarletteHTTPException)
async def custom_http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return JSONResponse(
            status_code=404,
            content={
                'detail': 'Endpoint not found. Verify the API base URL and use one of the available routes.',
                'available_endpoints': [
                    '/',
                    '/health',
                    '/ingest',
                    '/ingest/video',
                    '/events/recent',
                    '/metrics',
                    '/stream/status',
                    '/status',
                    '/anomalies',
                ],
                'requested_path': request.url.path,
            },
        )
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.detail})


@app.get('/anomalies')
async def get_anomalies():
    return analytics.get_anomalies()


@app.api_route('/{path_name:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'])
async def catch_all(path_name: str):
    return {
        'detail': 'Unknown endpoint. Verify the API base URL and use one of the available routes.',
        'available_endpoints': [
            '/',
            '/health',
            '/ingest',
            '/ingest/video',
            '/events/recent',
            '/metrics',
            '/stream/status',
            '/status',
            '/info',
            '/anomalies',
        ],
        'requested_path': f'/{path_name}',
    }
