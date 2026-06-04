import os
from src.detector.detect import load_model, detect_objects
from src.streamer.producer import produce_event_sync
from datetime import datetime, timezone

from src.schema.event_factory import build_event_payload

def process_image_file(image_path: str, camera_id: str = 'cam-1'):
    model = load_model()
    detections = detect_objects(model, image_path)
    clip_start_ts = datetime.now(timezone.utc)
    for idx, detection in enumerate(detections, start=1):
        event = build_event_payload(
            camera_id=camera_id,
            detections=[detection],
            visitor_id=f"VIS_{idx:04d}",
            frame_id=os.path.basename(image_path),
            clip_start_ts=clip_start_ts,
            frame_offset_ms=0,
            session_seq=1,
        )
        produce_event_sync(event)
