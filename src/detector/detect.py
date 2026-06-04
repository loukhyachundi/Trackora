import os
from typing import List, Dict
try:
    from ultralytics import YOLO
    _HAS_YOLO = True
except Exception:
    _HAS_YOLO = False

def load_model(weights: str = 'yolov8n.pt'):
    if not _HAS_YOLO:
        return None
    try:
        return YOLO(weights)
    except Exception:
        return None


def detect_objects(model, image_path: str) -> List[Dict]:
    """Run detection on an image and return simplified detections.
    Falls back to mocked detections if YOLO not available.
    """
    if model is None:
        # mocked detection
        return [
            {"id": 1, "label": "person", "confidence": 0.87, "bbox": [50,50,200,400]}
        ]

    results = model(image_path)
    detections = []
    for r in results:
        for det in r.boxes.data.tolist():
            x1, y1, x2, y2, conf, cls = det
            label = r.names[int(cls)] if hasattr(r, 'names') else str(int(cls))
            detections.append({
                "id": len(detections)+1,
                "label": label,
                "confidence": float(conf),
                "bbox": [float(x1), float(y1), float(x2), float(y2)]
            })
    return detections
